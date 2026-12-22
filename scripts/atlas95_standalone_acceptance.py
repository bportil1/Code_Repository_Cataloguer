"""Run local standalone acceptance checks on original temporary ATLAS sources."""
import argparse
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, analyze_1995_directory
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_analysis import atlas_syntax_response, python_syntax_response
from code_analyzer.source_index import SourceIndex, SourceIndexError
from code_analyzer.structured_export import export_canonical_group, validate_canonical_export

DIALECT = {'profile': 'ieee-716-1995'}
SOURCE = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\r\n"
          "C a complete multiword comment $\r\n"
          " 100002 CALCULATE, 'X' = 1 $\r\n"
          " 100003 FINISH $\r\n"
          " 100004 TERMINATE, ATLAS PROGRAM 'P' $\r\n")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run_acceptance(*, web=False):
    checks = []

    def run(name, operation):
        try:
            operation()
        except Exception as exc:
            checks.append({'name': name, 'status': 'failed',
                           'error': f'{type(exc).__name__}: {exc}'})
            return False
        checks.append({'name': name, 'status': 'passed'})
        return True

    with TemporaryDirectory(prefix='atlas95-acceptance-') as tmp:
        root = Path(tmp)
        (root / 'demo.as').write_bytes(SOURCE.encode('utf-8'))
        (root / 'nested').mkdir()
        (root / 'nested' / 'second.atl').write_bytes(SOURCE.encode('utf-8'))
        (root / 'ignored.txt').write_text('ignored', encoding='utf-8')
        (root / 'example.py').write_text('def increment(x):\n    return x + 1\n', encoding='utf-8')
        config = analysis_config_from_dialect(DIALECT)

        def single():
            response = atlas_syntax_response('demo.as', root, config)
            artifact = response['snapshot']['provider_artifact']
            require(response['source_view']['text'] == SOURCE, 'Source text differs')
            require(artifact['configuration']['standard_profile']['id'] == DIALECT['profile'], 'Profile differs')
            for key in ('ast', 'semantic', 'graph'):
                require(not artifact['standard_' + key + '_verification']['issue_counts'], key + ' issues')
            comments = artifact['standard_comment_records']['records']
            require(len(comments) == 1 and comments[0]['text'] == 'C a complete multiword comment $',
                    'Comment boundary differs')
            revision = response['ast_graph_view']['source_revision']
            for key in ('source_sequence_view', 'program_graph_view', 'overview_graph_view'):
                require(response[key]['source_revision'] == revision, key + ' revision differs')

        def python_regression():
            response = python_syntax_response('example.py', root)
            require(response['ok'] and response['ast_graph_view']['nodes'], 'Python AST unavailable')
            require('def increment' in response['source_view']['text'], 'Python source differs')

        def directory():
            result = analyze_1995_directory(root)
            require([f['path'] for f in result['files']] == ['demo.as', 'nested/second.atl'],
                    'Directory inventory differs')
            require(result['linkage_verified'] is False, 'Unexpected linkage claim')

        def export():
            scope = resolve_source_scope(root, {'mode': 'repository', 'language': 'atlas'})
            index = SourceIndex(root)
            group = analyze_and_index_group(index, {'scope': scope['scope'],
                'selection_id': scope['selection_id'], 'dialect': DIALECT})
            revision = group['analysis_revision']
            sid = group['analysis_snapshot']['snapshot_id']
            output = io.BytesIO()
            export_canonical_group(index, revision, output, snapshot_id=sid)
            envelope = json.loads(output.getvalue())
            require(validate_canonical_export(envelope)['snapshot_id'] == sid, 'Export identity differs')
            (root / 'demo.as').write_bytes(b'changed')
            try:
                export_canonical_group(index, revision, io.BytesIO(), snapshot_id=sid)
            except SourceIndexError:
                return
            finally:
                (root / 'demo.as').write_bytes(SOURCE.encode('utf-8'))
            raise ValueError('Stale export was accepted')

        def web_routes():
            from code_analyzer.web.app import create_app
            client = create_app(root).test_client()
            response = client.get('/api/atlas/standard-profiles')
            require(response.status_code == 200, 'Profile route failed')
            response = client.post('/api/atlas/analyze', json={'path': 'demo.as', 'dialect': DIALECT})
            require(response.status_code == 200 and response.get_json()['ok'], 'Analysis route failed')
            response = client.post('/api/atlas/analyze', json={'path': '../demo.as', 'dialect': DIALECT})
            require(response.status_code == 400, 'Traversal was not rejected')

        run('single_file_views', single)
        run('python_regression', python_regression)
        run('directory_inventory', directory)
        run('canonical_export_and_stale_source', export)
        if web:
            run('flask_routes', web_routes)
        else:
            checks.append({'name': 'flask_routes', 'status': 'not_requested'})

    return {'schema': 'code-analyzer.atlas95-standalone-acceptance@1',
            'status': 'failed' if any(c['status'] == 'failed' for c in checks) else 'passed',
            'checks': checks, 'browser_acceptance_verified': False,
            'pah_integration_verified': False, 'grammar_conformance_verified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--web', action='store_true', help='Also exercise Flask routes using the test client')
    args = parser.parse_args()
    report = run_acceptance(web=args.web)
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
