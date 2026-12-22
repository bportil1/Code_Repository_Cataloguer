"""Record local human acceptance observations for an ATLAS95 checkout."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

SCHEMA = 'code-analyzer.atlas95-review-evidence@1'
CHECKS = {
    'pah_instance': 'Open a PAH-managed Code Analyzer instance with the intended repository.',
    'ast_navigation': 'Inspect nested syntax and navigate between AST nodes and source.',
    'comment_boundaries': 'Check that multiword C comments remain intact through the terminator.',
    'graph_lenses': 'Inspect source-linked relationship lenses and their limitations.',
    'browser_workflow': 'Check file selection, reanalysis and revision changes in the browser.',
}


def git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def repository_root(path):
    return Path(os.fsdecode(git(path, 'rev-parse', '--show-toplevel').rstrip(b'\n'))).resolve()


def fingerprint(root):
    """Hash tracked and nonignored untracked working-tree contents locally."""
    names = git(root, 'ls-files', '--cached', '--others', '--exclude-standard', '-z').split(b'\0')
    digest = hashlib.sha256()
    for raw in sorted(set(names) - {b''}):
        path = root / os.fsdecode(raw)
        if path.parent.resolve() != path.parent:
            raise ValueError('Symlinked checkout directories are unsupported')
        digest.update(len(raw).to_bytes(8, 'big'))
        digest.update(raw)
        try:
            before = path.lstat()
        except FileNotFoundError:
            digest.update(b'missing')
            continue
        if stat.S_ISLNK(before.st_mode):
            data = os.fsencode(os.readlink(path))
            digest.update(b'link' + hashlib.sha256(data).digest())
        elif stat.S_ISREG(before.st_mode):
            file_hash = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(65536), b''):
                    file_hash.update(chunk)
            after = path.lstat()
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                    after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError('Checkout changed during fingerprinting')
            digest.update(b'file' + bytes([bool(before.st_mode & 0o111)]) + file_hash.digest())
        else:
            raise ValueError('Unsupported checkout entry type, including submodules')
    return digest.hexdigest()


def evidence_path(root, revision):
    raw = os.fsdecode(git(root, 'rev-parse', '--git-path', 'atlas95-review').rstrip(b'\n'))
    directory = Path(raw)
    if not directory.is_absolute():
        directory = root / directory
    return directory / (revision + '.json')


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         delete=False) as stream:
            temp = Path(stream.name)
            json.dump(record, stream, indent=2, sort_keys=True)
            stream.write('\n')
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def load(path, revision):
    record = json.loads(path.read_text(encoding='utf-8'))
    if record.get('schema') != SCHEMA or record.get('checkout_sha256') != revision:
        raise ValueError('Evidence identity mismatch')
    checks = record.get('checks')
    if not isinstance(checks, dict) or set(checks) != set(CHECKS):
        raise ValueError('Invalid check inventory')
    for item in checks.values():
        if not isinstance(item, dict) or item.get('status') not in ('pending', 'passed', 'failed'):
            raise ValueError('Invalid check status')
        if item['status'] != 'pending' and (not isinstance(item.get('note'), str) or not item['note'].strip()):
            raise ValueError('Completed checks require a note')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('init')
    sub.add_parser('status')
    record_parser = sub.add_parser('record')
    record_parser.add_argument('check', choices=CHECKS)
    record_parser.add_argument('status', choices=('passed', 'failed', 'pending'))
    record_parser.add_argument('--note', default='')
    args = parser.parse_args()
    if args.action == 'record' and args.status != 'pending' and not args.note.strip():
        parser.error('A note is required for passed or failed checks')
    try:
        root = repository_root(args.repo)
        revision = fingerprint(root)
        path = evidence_path(root, revision)
        if args.action == 'init':
            if path.exists():
                raise ValueError('Evidence already exists for this checkout')
            record = {'schema': SCHEMA, 'checkout_sha256': revision, 'created_at': now(),
                      'checks': {key: {'status': 'pending'} for key in CHECKS}}
            save(path, record)
        elif not path.exists():
            raise ValueError('No evidence for this checkout. Run init first.')
        else:
            record = load(path, revision)
        if args.action == 'record':
            record['checks'][args.check] = {'status': args.status, 'note': args.note.strip(),
                                          'recorded_at': now()}
            save(path, record)
        print(json.dumps(record, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError, TypeError) as exc:
        parser.exit(1, f'Review evidence unavailable: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
