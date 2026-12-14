"""Group membership, provider evidence and revision-bound identities."""
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import pytest

from code_analyzer import group_analysis as group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.language_providers.navigation import SourceChangedError


def add(root, path, text):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


def request(root, language='atlas', **settings):
    manifest = resolve_source_scope(root, {'mode': 'repository', 'language': language})
    return {'scope': manifest['scope'], 'selection_id': manifest['selection_id'], **settings}


@pytest.mark.parametrize('language,suffix,text', [('atlas', 'as', 'BEGIN$\nMEASURE VOLTAGE$\nEND$'),
                                                ('python', 'py', 'def f():\n    return 1\n')])
def test_preserves_local_artifacts_and_namespaces_every_occurrence(tmp_path, language, suffix, text):
    for path in (f'a.{suffix}', f'nested/a.{suffix}'):
        add(tmp_path, path, text)
    req = request(tmp_path, language)
    result = group.analyze_source_group(tmp_path, req)
    assert result == group.analyze_source_group(tmp_path, req)
    assert result['complete'] and result['counts'] == {'analyzed': 2, 'failed': 0, 'stale': 0}
    assert not result['cross_file_resolution'] and not result['atomic_snapshot']
    a, b = result['files']
    assert a['source_id'] != b['source_id']
    assert a['source_sha256'] == b['source_sha256']
    assert a['analysis']['source_view']['text'] == text
    assert a['analysis']['snapshot']['provider_artifact']['structural_ast']['nodes'][0]['id'] == b['analysis']['snapshot']['provider_artifact']['structural_ast']['nodes'][0]['id']
    for lens, projected in result['graphs'].items():
        view = projected['graph_view']
        assert view['source_revision'] == result['analysis_revision']
        nodes, edges = view['nodes'], view['edges']
        ids = {n['id'] for n in nodes}
        assert len(ids) == len(nodes)
        assert len({e['id'] for e in edges}) == len(edges)
        evidence = {r['id']: r for r in projected['evidence']}
        assert len(evidence) == len(nodes) + len(edges)
        assert len(nodes) == 2 + sum(len(row['analysis'][lens]['nodes']) for row in (a, b))
        assert sum(e['kind'] != 'file_contains' for e in edges) == sum(len(row['analysis'][lens]['edges']) for row in (a, b))
        for edge in edges:
            assert edge['source'] in ids and edge['target'] in ids
            assert evidence[edge['source']]['source_id'] == evidence[edge['target']]['source_id']
            assert not edge['traceable']
        for node in nodes:
            ref = evidence[node['id']]
            if ref['kind'] == 'node':
                original = next(r for r in (a,b) if r['source_id'] == ref['source_id'])['analysis'][lens]['nodes']
                assert any(n['id'] == ref['local_id'] and n['label'] == node['label'] for n in original)
    syntax_ids = {n['id'] for n in result['graphs']['ast_graph_view']['graph_view']['nodes']}
    assert {n['id'] for n in result['graphs']['source_sequence_view']['graph_view']['nodes']} <= syntax_ids
    if language == 'python':
        assert 'graph_view' not in result['graphs']
    else:
        assert 'graph_view' in result['graphs']


def test_revision_changes_without_reassigning_file_identity(tmp_path):
    add(tmp_path, 'a.as', 'TEST A$')
    req = request(tmp_path)
    before = group.analyze_source_group(tmp_path, req)
    add(tmp_path, 'a.as', 'TEST B$')
    after = group.analyze_source_group(tmp_path, req)
    assert before['analysis_revision'] != after['analysis_revision']
    assert before['files'][0]['source_id'] == after['files'][0]['source_id']
    different_config = group.analyze_source_group(tmp_path, {**req, 'dialect': {'profile':'semicolon'}})
    assert different_config['analysis_revision'] != after['analysis_revision']
    other = tmp_path / 'other'; other.mkdir()
    add(other, 'a.as', 'TEST B$')
    assert group.analyze_source_group(other, request(other))['files'][0]['source_id'] != after['files'][0]['source_id']


def test_reviewed_membership_rechecked_before_parsing(tmp_path, monkeypatch):
    add(tmp_path, 'a.as', 'END$')
    req = request(tmp_path)
    add(tmp_path, 'b.as', 'END$')
    def never(*args):
        pytest.fail('Must not parse a changed reviewed scope')
    monkeypatch.setattr(group, 'atlas_syntax_response', never)
    with pytest.raises(SourceChangedError, match='membership changed'):
        group.analyze_source_group(tmp_path, req)


def test_partial_failure_keeps_every_member_and_other_results(tmp_path):
    add(tmp_path, 'good.py', 'x = 1')
    (tmp_path / 'bad.py').write_bytes(b'# coding: unavailable_encoding\n')
    add(tmp_path, 'invalid.py', 'def broken(')
    result = group.analyze_source_group(tmp_path, request(tmp_path, 'python'))
    assert not result['complete'] and result['counts'] == {'analyzed': 2, 'failed': 1, 'stale': 0}
    rows = {r['path']: r for r in result['files']}
    assert rows['bad.py']['status'] == 'failed' and 'analysis' not in rows['bad.py']
    assert rows['invalid.py']['analysis']['snapshot']['diagnostics']
    assert rows['good.py']['analysis']['snapshot']['provider_artifact']['structural_ast']['summary']['syntax_parsed']
    assert all(e['source_id'] != rows['bad.py']['source_id'] for e in result['graphs']['ast_graph_view']['evidence'])


def test_end_recheck_marks_changed_source_and_membership(tmp_path, monkeypatch):
    add(tmp_path, 'a.as', 'END$'); add(tmp_path, 'b.as', 'END$')
    req = request(tmp_path)
    original = group.atlas_syntax_response
    def modify(path, root, config):
        if path == 'b.as':
            add(root, 'a.as', 'MEASURE X$'); add(root, 'new.as', 'END$')
        return original(path, root, config)
    monkeypatch.setattr(group, 'atlas_syntax_response', modify)
    result = group.analyze_source_group(tmp_path, req)
    assert not result['membership_current'] and not result['complete']
    a, b = result['files']
    assert a['status'] == 'stale' and a['analysis']['source_view']['text'] == 'END$'
    assert b['status'] == 'analyzed'
    assert all(e['source_id'] == b['source_id'] for g in result['graphs'].values() for e in g['evidence'])


def test_deleted_or_symlinked_member_not_followed(tmp_path, monkeypatch):
    add(tmp_path, 'a.as', 'END$'); add(tmp_path, 'b.as', 'END$')
    req = request(tmp_path)
    original = group.atlas_syntax_response
    def replace(path, root, config):
        if path == 'a.as':
            (root / 'b.as').unlink(); (root / 'b.as').symlink_to(root / 'a.as')
        return original(path, root, config)
    monkeypatch.setattr(group, 'atlas_syntax_response', replace)
    result = group.analyze_source_group(tmp_path, req)
    assert result['counts'] == {'analyzed':1,'failed':1,'stale':0}
    assert not result['membership_current']


def test_large_group_not_browsing_page_limited(tmp_path):
    for i in range(105):
        add(tmp_path, f'{i:03}.as', 'END$\n' * 51)
    result = group.analyze_source_group(tmp_path, request(tmp_path))
    assert result['complete'] and result['counts']['analyzed'] == 105
    view = result['graphs']['source_sequence_view']['graph_view']
    assert sum(n['kind'] != 'source_file' for n in view['nodes']) == 5355
    assert sum(e['kind'] == 'adjacent_statement_in_source' for e in view['edges']) == 5250


def test_empty_scope_and_invalid_settings(tmp_path):
    req = request(tmp_path)
    result = group.analyze_source_group(tmp_path, req)
    assert result['complete'] and not result['files']
    assert all(not graph['graph_view']['nodes'] for graph in result['graphs'].values())
    with pytest.raises(ValueError): group.analyze_source_group(tmp_path, {**req, 'dialect': {'profile': 'unknown'}})
    with pytest.raises(ValueError): group.analyze_source_group(tmp_path, request(tmp_path, 'python', dialect={}))
    with pytest.raises(ValueError): group.analyze_source_group(tmp_path, {'scope': req['scope']})


def test_group_route_active_root_and_conflict(tmp_path, monkeypatch):
    add(tmp_path, 'a.as', 'END$')
    routes = {}
    class App:
        def post(self, url): return lambda fn: routes.setdefault(url, fn)
    req = request(tmp_path)
    flask_request = SimpleNamespace(get_json=lambda **kw: req)
    monkeypatch.setitem(sys.modules, 'flask', SimpleNamespace(request=flask_request, jsonify=lambda x:x))
    register = runpy.run_path(str(Path(__file__).parents[1] / 'code_analyzer/web/source_scope_routes.py'))['register_source_scope_routes']
    register(App(), SimpleNamespace(project_root=tmp_path))
    endpoint = routes['/api/source-scope/analyze']
    assert endpoint()['counts']['analyzed'] == 1
    add(tmp_path, 'b.as', 'END$')
    assert endpoint()[1] == 409
