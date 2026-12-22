"""Check the local Code Analyzer side of the PAH runtime contract."""
import argparse
import json
import os
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from code_analyzer.integrations.pah import create_runtime_adapter
from code_analyzer.process_ui import configuration_from_environment
from scripts.atlas95_standalone_acceptance import SOURCE, run_acceptance as standalone_acceptance


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run_acceptance(*, require_web=False):
    checks = []

    def run(name, operation):
        try:
            operation()
        except Exception as exc:
            checks.append({'name': name, 'status': 'failed',
                           'error': f'{type(exc).__name__}: {exc}'})
            return
        checks.append({'name': name, 'status': 'passed'})

    with TemporaryDirectory(prefix='atlas95-host-contract-') as tmp:
        base = Path(tmp)
        roots = [base / 'repo-a', base / 'repo-b']
        runtimes = [base / 'runtime-a', base / 'runtime-b']
        for root, runtime in zip(roots, runtimes):
            root.mkdir()
            runtime.mkdir()
            (root / 'demo.as').write_bytes(SOURCE.encode('utf-8'))

        adapter = create_runtime_adapter()
        context = {'resources': {'repository': roots[0]}, 'project_root': roots[1]}

        def binding():
            require(adapter is not create_runtime_adapter(), 'Adapter factory reused an instance')
            require(not adapter.launch(context={})['launched'], 'Unbound launch accepted')
            require(not adapter.launch(context=context, detached=True)['launched'],
                    'Detached launch bypassed host supervision')

        def runtime_configuration():
            for i, (root, runtime) in enumerate(zip(roots, runtimes)):
                env = {'PAH_MODULE_INSTANCE_ID': f'acceptance:{i}',
                       'PAH_MODULE_RUNTIME_DIR': str(runtime),
                       'PAH_MODULE_PORT': str(39001 + i),
                       'CODE_ANALYZER_INITIAL_REPOSITORY': str(root)}
                config = configuration_from_environment(env)
                require(config['project_root'] == root.resolve(), 'Repository binding differs')
                require(config['runtime_dir'] == runtime.resolve(), 'Runtime binding differs')
                require(config['host'] == '127.0.0.1', 'Non-loopback binding')
                require(config['instance_id'] == env['PAH_MODULE_INSTANCE_ID'], 'Instance ID differs')
                for key in env:
                    try:
                        configuration_from_environment({k: v for k, v in env.items() if k != key})
                    except RuntimeError:
                        continue
                    raise ValueError(f'Missing {key} was accepted')

        def isolated_processes():
            code = ("import json; from code_analyzer.process_ui import configuration_from_environment; "
                    "c = configuration_from_environment(); "
                    "print(json.dumps({k: str(v) for k, v in c.items()}))")
            project = Path(__file__).resolve().parents[1]
            for i, (root, runtime) in enumerate(zip(roots, runtimes)):
                env = os.environ.copy()
                env.update(PAH_MODULE_INSTANCE_ID=f'acceptance:{i}',
                           PAH_MODULE_RUNTIME_DIR=str(runtime), PAH_MODULE_PORT=str(39001 + i),
                           CODE_ANALYZER_INITIAL_REPOSITORY=str(root),
                           PYTHONDONTWRITEBYTECODE='1')
                child = subprocess.run([sys.executable, '-c', code], cwd=project, env=env,
                                       capture_output=True, text=True, timeout=15, check=True)
                config = json.loads(child.stdout)
                require(config['project_root'] == str(root.resolve()), 'Child repository differs')
                require(config['runtime_dir'] == str(runtime.resolve()), 'Child runtime differs')
                require(config['instance_id'] == f'acceptance:{i}', 'Child instance differs')
                require(config['host'] == '127.0.0.1', 'Child host differs')

        def launch_spec():
            spec = adapter.process_launch_spec(context=context)
            require(spec['command'] == [sys.executable, '-m', 'code_analyzer.process_ui'], 'Command differs')
            require(spec['env']['CODE_ANALYZER_INITIAL_REPOSITORY'] == str(roots[0].resolve()),
                    'Explicit repository resource did not take precedence')
            require(spec['requested_port'] == 0 and spec['ui_path'] == '/', 'Host launch contract differs')
            second = adapter.process_launch_spec(context={'project_root': roots[1]})
            require(second['env']['CODE_ANALYZER_INITIAL_REPOSITORY'] == str(roots[1].resolve()),
                    'Independent repository binding differs')
            require(adapter.launch(context=context)['launched'], 'Hosted surface unavailable')

        run('adapter_binding', binding)
        run('process_configuration', runtime_configuration)
        run('isolated_process_configuration', isolated_processes)
        if adapter.status(context=context)['available']:
            run('launch_spec', launch_spec)
            def web_routes():
                report = standalone_acceptance(web=True)
                require(report['status'] == 'passed', str(report['checks']))
            run('flask_routes', web_routes)
        else:
            checks.append({'name': 'launch_spec_and_flask_routes',
                           'status': 'failed' if require_web else 'unavailable',
                           'error': 'Flask web dependency is not installed'})

    status = ('failed' if any(c['status'] == 'failed' for c in checks)
              else 'partial' if any(c['status'] == 'unavailable' for c in checks) else 'passed')
    return {'schema': 'code-analyzer.atlas95-pah-contract-acceptance@1',
            'status': status, 'checks': checks, 'live_pah_verified': False,
            'browser_acceptance_verified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-web', action='store_true', help='Fail if Flask is unavailable')
    args = parser.parse_args()
    report = run_acceptance(require_web=args.require_web)
    print(json.dumps(report, sort_keys=True))
    return 1 if report['status'] == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
