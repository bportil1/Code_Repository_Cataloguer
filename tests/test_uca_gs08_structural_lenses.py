"""Shared syntax lenses preserve source identity and distinguish text from flow."""
import ast
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from code_analyzer.atlas_graph_presentation import atlas_graph_view
from code_analyzer.language_providers.navigation import build_navigation_snapshot
from code_analyzer.language_providers.python_syntax import build_python_syntax
from code_analyzer.syntax_tree_presentation import syntax_analysis_views

ROOT = Path(__file__).parents[1]


def check_views(tree, views):
    hierarchy, sequence = views['ast_graph_view'], views['source_sequence_view']
    expected = sorted((n for n in tree['nodes'] if n['syntax_role'] == 'statement'),
                      key=lambda n: n.get('navigation_span', n['span'])['start']['offset'])
    assert [n['id'] for n in hierarchy['nodes']] == [n['id'] for n in tree['nodes']]
    assert [n['id'] for n in sequence['nodes']] == [n['id'] for n in expected]
    assert [(e['source'], e['target']) for e in sequence['edges']] == [
        (a['id'], b['id']) for a, b in zip(expected, expected[1:])]
    assert all(e['kind'] == 'adjacent_statement_in_source' and not e['traceable'] for e in sequence['edges'])
    assert sequence['source_revision'] == hierarchy['source_revision']
    assert sequence['view_id'] != hierarchy['view_id']
    assert sequence['graph_role'] != hierarchy['graph_role']
    assert sequence['display']['coverage']['total_nodes'] == len(expected)
    assert sequence['display']['coverage']['total_edges'] == max(0, len(expected)-1)
    return expected


def test_python_source_sequence_contains_nested_statements_not_expressions():
    text = '@decorator\ndef f(x):\n    if x:\n        return 1\n    else:\n        return 2\n    unreachable = 3\nx=1; y=2\n'
    tree = build_python_syntax(text, relative_path='test.py')
    views = syntax_analysis_views(tree, relative_path='test.py', source_revision='rev')
    records = check_views(tree, views)
    assert len(records) == sum(isinstance(n, ast.stmt) for n in ast.walk(ast.parse(text)))
    assert [n['kind'] for n in records] == ['FunctionDef', 'If', 'Return', 'Return', 'Assign', 'Assign', 'Assign']
    assert records[0]['navigation_span']['start']['offset'] == text.index('def f')
    assert records[-2]['navigation_span']['start']['offset'] < records[-1]['navigation_span']['start']['offset']
    assert all('not execution flow' in v['title'] for v in views.values())


def test_atlas_sequence_reuses_every_flat_statement_id(tmp_path):
    (tmp_path/'a.as').write_text('BEGIN A$\nMEASURE (X)$\nBEGIN B$\nAPPLY Y$\nEND$\nEND$')
    snapshot = build_navigation_snapshot('a.as', tmp_path, include_provider_artifact=True)
    artifact = snapshot['provider_artifact']
    tree = artifact['structural_ast']
    candidate = atlas_graph_view(snapshot)
    records = check_views(tree, syntax_analysis_views(tree, relative_path='a.as', source_revision=candidate['source_revision']))
    assert [n['id'] for n in records] == [n['id'] for n in artifact['statements']]
    assert len(records) == 6
    assert len(tree['nodes']) > len(records)
    assert len({n['parent_id'] for n in records}) == 2


@pytest.mark.parametrize('text,count', [('',0), ('def f(:',0), ('pass',1), ('x=1\n'*5101,5101)])
def test_empty_invalid_and_large_sequence(text,count):
    tree = build_python_syntax(text, relative_path='a.py')
    views = syntax_analysis_views(tree, relative_path='a.py', source_revision='rev')
    assert len(check_views(tree,views)) == count


def test_invalid_statement_span_fails_instead_of_inventing_order():
    tree = build_python_syntax('x=1', relative_path='a.py')
    next(n for n in tree['nodes'] if n['syntax_role']=='statement')['navigation_span'] = None
    with pytest.raises(ValueError, match='no source position'):
        syntax_analysis_views(tree, relative_path='a.py', source_revision='rev')


def test_both_analysis_routes_expose_lenses(tmp_path, monkeypatch):
    (tmp_path/'a.as').write_text('TEST A$\nMEASURE X$\nEND$')
    (tmp_path/'a.py').write_text('x=1\ny=2')
    routes = {}
    class App:
        logger = SimpleNamespace(exception=lambda *a, **k: None)
        def get(self, url):
            return lambda f: routes.setdefault(url, f)
        post = get
    request = SimpleNamespace(data={'path':'a.as'})
    request.get_json = lambda **kw: request.data
    monkeypatch.setitem(sys.modules, 'flask', SimpleNamespace(request=request, jsonify=lambda x:x))
    analyzer = SimpleNamespace(project_root=tmp_path)
    for module, fn in [('atlas_routes.py','register_atlas_routes'), ('python_syntax_routes.py','register_python_syntax_routes')]:
        runpy.run_path(str(ROOT/'code_analyzer/web'/module))[fn](App(),analyzer)
    for api, path, expected in [('atlas','a.as',3),('python-syntax','a.py',2)]:
        request.data = {'path':path}
        result = routes[f'/api/{api}/analyze']()
        assert result['ok']
        assert len(check_views(result['snapshot']['provider_artifact']['structural_ast'],result)) == expected


def test_large_atlas_sequence_retains_all_statements(tmp_path):
    (tmp_path/'large.as').write_text('MEASURE X$\n' * 5101)
    snapshot = build_navigation_snapshot('large.as', tmp_path, include_provider_artifact=True)
    tree = snapshot['provider_artifact']['structural_ast']
    views = syntax_analysis_views(tree, relative_path='large.as', source_revision='rev')
    assert len(check_views(tree, views)) == 5101
    assert len(views['source_sequence_view']['edges']) == 5100
