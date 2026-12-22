"""Run local ATLAS95 release checks and report remaining acceptance gates."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def command_check(name, command):
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONPATH'] = str(ROOT)
    try:
        result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True,
                                text=True, check=False)
    except OSError as exc:
        return {'name': name, 'status': 'failed', 'error': str(exc)}
    output = result.stdout + result.stderr
    check = {'name': name, 'status': 'passed' if result.returncode == 0 else 'failed',
             'exit_code': result.returncode}
    if name == 'python_unittest':
        match = re.search(r'Ran (\d+) tests? in ', output)
        if match:
            check['tests_run'] = int(match.group(1))
        if not match or not check.get('tests_run'):
            check['status'] = 'failed'
        skipped = re.search(r'skipped=(\d+)', output)
        if skipped:
            check['skipped'] = int(skipped.group(1))
    if name == 'host_contract' and result.returncode == 0:
        try:
            report = json.loads(result.stdout)
            check['contract_status'] = report['status']
            if report['status'] == 'partial':
                check['status'] = 'partial'
            elif report['status'] != 'passed':
                check['status'] = 'failed'
        except (ValueError, KeyError, TypeError):
            check['status'] = 'failed'
    if check['status'] == 'failed':
        check['output'] = output
    return check


def release_status(checks):
    if any(c['status'] == 'failed' for c in checks):
        return 'blocked'
    return 'local_checks_passed_pending_live_acceptance'


def run_checks(*, require_web=False):
    python = sys.executable
    checks = [command_check('python_unittest', [python, '-m', 'unittest', 'discover',
                                                '-s', 'tests', '-p', 'test_atlas95*']),
              command_check('standalone', [python, 'scripts/atlas95_standalone_acceptance.py']),
              command_check('large_program', [python, 'scripts/atlas95_verify_large.py',
                                              '--statements', '1000'])]
    pah_command = [python, 'scripts/atlas95_pah_acceptance.py']
    if require_web:
        pah_command.append('--require-web')
    checks.append(command_check('host_contract', pah_command))
    if require_web:
        checks.append(command_check('flask_routes', [python, 'scripts/atlas95_standalone_acceptance.py', '--web']))
    node = shutil.which('node')
    if node:
        for file in sorted((ROOT / 'tests').glob('test_atlas95*.cjs')):
            checks.append(command_check(file.name, [node, str(file)]))
    else:
        checks.append({'name': 'javascript_checks', 'status': 'unavailable', 'error': 'Node.js not found'})
    pending = ['live_pah_instance_acceptance', 'interactive_browser_acceptance',
               'independent_ieee_conformance_review']
    if any(c['name'] == 'host_contract' and c['status'] == 'partial' for c in checks):
        pending.append('local_flask_route_acceptance')
    if any(c['name'] == 'javascript_checks' and c['status'] == 'unavailable' for c in checks):
        pending.append('javascript_checks')
    return {'schema': 'code-analyzer.atlas95-release-check@1', 'status': release_status(checks),
            'checks': checks, 'web_required': require_web,
            'pending': pending,
            'release_published': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-web', action='store_true', help='Require local Flask route acceptance')
    args = parser.parse_args()
    report = run_checks(require_web=args.require_web)
    print(json.dumps(report, sort_keys=True))
    return 1 if report['status'] == 'blocked' else 0


if __name__ == '__main__':
    raise SystemExit(main())
