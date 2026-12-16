"""Local, opt-in comparison against independently reviewed source expectations.

Run as a module with a source root and a JSON manifest. No network, execution
of source files, generated reference expectations, or claims of conformance.
This checks per-file validation artifacts; group binding review is separate.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re

from .dialect import analysis_config_from_dialect
from .standard_profiles import IEEE_716_1989, STANDARD_PROFILES
from .validation import ENCODINGS, _decode_legacy, validate_source

MANIFEST_SCHEMA = 'code-analyzer.atlas.reviewed-corpus@1'
REPORT_SCHEMA = 'code-analyzer.atlas.reviewed-corpus-report@1'
_ALLOWED_ROOTS = frozenset({'summary', 'coverage', 'statements', 'diagnostics',
    'structural_ast_summary', 'symbol_index_summary', 'standard_boundary_observations',
    'standard_outer_grammar', 'standard_control_grammar', 'standard_symbol_evidence',
    'standard_operation_evidence', 'standard_transfer_evidence'})
_HASH = re.compile(r'[a-f0-9]{64}\Z')


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _validate_manifest(manifest):
    if not isinstance(manifest, dict) or manifest.get('schema') != MANIFEST_SCHEMA:
        raise ValueError('Unsupported reviewed-corpus manifest schema')
    if manifest.get('profile') != IEEE_716_1989:
        raise ValueError('Explicit IEEE 716-1989 profile required')
    if manifest.get('profile_revision') != STANDARD_PROFILES[IEEE_716_1989].revision:
        raise ValueError('Manifest profile revision does not match installed profile')
    cases = manifest.get('cases')
    if not isinstance(cases, list) or not cases:
        raise ValueError('At least one reviewed case required')
    seen = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError('Invalid case record')
        name = case.get('path')
        if not _text(name) or '\\' in name or '\x00' in name or ':' in name:
            raise ValueError('Use a relative POSIX source path')
        p = PurePosixPath(name)
        if p.is_absolute() or '..' in p.parts or p.as_posix() != name or name == '.':
            raise ValueError('Use a normalized contained source path')
        if name in seen:
            raise ValueError('Duplicate source case')
        seen.add(name)
        if not isinstance(case.get('sha256'), str) or not _HASH.fullmatch(case['sha256']):
            raise ValueError('Each case requires a lowercase SHA-256 of reviewed bytes')
        if case.get('origin') not in ('authored_fixture', 'user_supplied_real_source'):
            raise ValueError('Declare fixture or real-source origin')
        if not _text(case.get('reference')):
            raise ValueError('Identify the independent source of expected results')
        if case.get('encoding', 'auto') not in ENCODINGS:
            raise ValueError('Unsupported source encoding')
        checks = case.get('checks')
        if not isinstance(checks, list) or not checks:
            raise ValueError('At least one explicit expected result is required per case')
        paths = set()
        for check in checks:
            if not isinstance(check, dict) or 'expected' not in check or not _text(check.get('basis')):
                raise ValueError('Each check requires expected value and reference basis')
            loc = check.get('path')
            if (not isinstance(loc, list) or len(loc) < 2 or
                    not isinstance(loc[0], str) or loc[0] not in _ALLOWED_ROOTS or
                    any(not (_text(x) or (type(x) is int and x >= 0)) for x in loc)):
                raise ValueError('Invalid validation artifact selector')
            if tuple(loc) in paths:
                raise ValueError('Duplicate result selector')
            paths.add(tuple(loc))
            # Reject values not representable in a standard JSON reference manifest.
            json.dumps(check['expected'], allow_nan=False)
    return cases


def _contained_file(root, name):
    current = root
    for part in PurePosixPath(name).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('Symlink source paths are not accepted')
    if not current.is_file() or not current.resolve().is_relative_to(root):
        raise ValueError('Missing or non-contained source file')
    return current


def _get(data, path):
    for part in path:
        if isinstance(data, dict) and isinstance(part, str):
            data = data[part]
        elif isinstance(data, list) and type(part) is int:
            data = data[part]
        else:
            raise KeyError(part)
    return data


def validate_reviewed_corpus(root: Path, manifest: dict) -> dict:
    """Compare explicitly selected, hash-bound cases; never certify a dialect.

    The caller supplies independent expectations. Their claimed origin is not
    independently authenticated. Unlisted files and unasserted results are not
    covered. Source is read once per case; failures are retained in the report.
    """
    cases = _validate_manifest(manifest)
    root = Path(root).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Source root must be a directory')
    config = analysis_config_from_dialect({'profile': IEEE_716_1989})
    records = []
    for case in cases:
        row = {'path': case['path'], 'origin': case['origin'], 'reference': case['reference'],
               'expected_sha256': case['sha256'], 'checks': [], 'status': 'blocked'}
        records.append(row)
        try:
            raw = _contained_file(root, case['path']).read_bytes()
            digest = sha256(raw).hexdigest()
            row['actual_sha256'] = digest
            if digest != case['sha256']:
                row['reason'] = 'source_revision_mismatch'
                continue
            source, codec, warning = _decode_legacy(raw, case.get('encoding', 'auto'))
            if '\x00' in source:
                raise ValueError('NUL in decoded source')
            result = validate_source(source, source_name=case['path'], config=config,
                                     raw_sha256=digest, byte_count=len(raw),
                                     encoding_candidate=codec, encoding_warning=warning)
        except (OSError, UnicodeError, ValueError) as exc:
            row['reason'] = 'source_unavailable_or_invalid'
            row['error_type'] = type(exc).__name__
            continue
        if warning:
            row['reason'] = 'unverified_encoding_fallback'
            continue
        row['roundtrip_complete'] = result['source']['roundtrip_complete']
        for check in case['checks']:
            entry = {'path': check['path'], 'basis': check['basis'], 'expected': check['expected']}
            try:
                entry['actual'] = _get(result, check['path'])
                # JSON encoding distinguishes bools from integers and compares
                # complete nested values, not just a subset of the result.
                equal = json.dumps(entry['actual'], sort_keys=True, allow_nan=False) == json.dumps(entry['expected'], sort_keys=True, allow_nan=False)
                entry['status'] = 'matched' if equal else 'mismatch'
            except (KeyError, IndexError):
                entry['status'] = 'missing_result'
            row['checks'].append(entry)
        row['status'] = ('matched_declared_expectations' if row['roundtrip_complete'] and
                         all(c['status']=='matched' for c in row['checks']) else 'mismatch')
    matched = sum(r['status']=='matched_declared_expectations' for r in records)
    return {'schema': REPORT_SCHEMA, 'profile': config.lexical_configuration()['standard_profile'],
            'source_policy': 'local_private_report_may_contain_identifiers',
            'basis': 'declared_expectations_only_not_conformance',
            'cases': records, 'summary': {'cases': len(records), 'matched': matched,
                'mismatch': sum(r['status']=='mismatch' for r in records),
                'blocked': sum(r['status']=='blocked' for r in records),
                'matched_authored_fixtures': sum(r['origin']=='authored_fixture' and r['status']=='matched_declared_expectations' for r in records),
                'matched_declared_real_sources': sum(r['origin']=='user_supplied_real_source' and r['status']=='matched_declared_expectations' for r in records)},
            'all_declared_expectations_matched': matched == len(records),
            'grammar_conformance_verified': False, 'real_source_acceptance_established': False,
            'limitations': ['Case origins and independent expectations require human verification',
                'Unlisted files, unasserted outputs and cross-file group semantics are not validated']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    report = validate_reviewed_corpus(args.root, json.loads(args.manifest.read_text(encoding='utf-8')))
    print(json.dumps(report, indent=2, ensure_ascii=True, allow_nan=False))
    return 0 if report['all_declared_expectations_matched'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
