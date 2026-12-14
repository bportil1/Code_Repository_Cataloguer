"""Detailed Python AST is opt-in, source bound and independent of catalog behavior."""
import ast
import json
from pathlib import Path
import sys
import runpy
from types import SimpleNamespace

import pytest

from code_analyzer.language_providers.navigation import build_navigation_snapshot, SourceChangedError
from code_analyzer.language_providers.python_syntax import build_python_syntax, decode_python_source
from code_analyzer.language_providers.inventory import python_files, atlas_files
from code_analyzer.syntax_tree_presentation import syntax_tree_graph_view

# Exercise the route module without importing the optional Flask app.
_routes = runpy.run_path(str(Path(__file__).parents[1] / "code_analyzer/web/python_syntax_routes.py"))
python_syntax_response = _routes["python_syntax_response"]
register_python_syntax_routes = _routes["register_python_syntax_routes"]


def snippet(text, span):
    return text[span['start']['offset']:span['end']['offset']]


def test_every_native_ast_occurrence_and_field_is_preserved():
    text = '''@decorate(1)
async def outer(a: int, /, b=2, *, c=None):
    class Inner:
        def f(self):
            return {**a, "x": b}
    async for i in a:
        if i:
            await f(i)
    return [x+1 for x in a if x]
'''
    tree = build_python_syntax(text, relative_path='a.py')
    native = ast.parse(text, type_comments=True)
    assert len(tree['nodes']) == len(list(ast.walk(native)))
    nodes = tree['nodes']
    assert len({n['id'] for n in nodes}) == len(nodes)
    assert tree['root_ids'] == [nodes[0]['id']]
    assert nodes[0]['kind'] == 'Module'
    assert not tree['summary']['semantics_verified']
    function = next(n for n in nodes if n['kind']=='AsyncFunctionDef')
    assert snippet(text, function['native_span']).startswith('async def')
    assert snippet(text, function['span']).startswith('decorate(1)')
    decorator = next(n for n in nodes if n['field']=='decorator_list')
    assert decorator['parent_id'] == function['id'] and decorator['field_index'] == 0
    assert snippet(text, decorator['native_span']) == 'decorate(1)'
    dictionary = next(n for n in nodes if n['kind']=='Dict')
    assert dictionary['fields']['keys'] == [None, {'ast_child': True}]
    assert any(n['kind']=='Load' and n['navigation_span'] is None and n['span_quality']=='context_only' for n in nodes)
    view = syntax_tree_graph_view(tree, relative_path='a.py', source_revision='test')
    assert len(view['nodes']) == len(nodes)
    assert len(view['edges']) == len(nodes)-1
    assert all(e['kind']=='structural_contains' and not e['traceable'] for e in view['edges'])
    assert next(e for e in view['edges'] if e['target']==decorator['id'])['label'] == 'decorator_list[0]'


@pytest.mark.parametrize('newline', ['\n', '\r\n', '\r'])
def test_native_byte_columns_converted_to_exact_character_offsets(newline):
    text = f'é = "😀"; result = é{newline}x = "Ω"; print(x){newline}'
    tree = build_python_syntax(text, relative_path='unicode.py')
    name = next(n for n in tree['nodes'] if n['kind']=='Name' and n['name']=='result')
    assert snippet(text, name['native_span']) == 'result'
    assert name['native_span']['start']['offset'] == text.index('result')
    assert name['native_span']['start']['column'] == text.index('result') + 1
    call = next(n for n in tree['nodes'] if n['kind']=='Call')
    assert snippet(text, call['native_span']) == 'print(x)'
    assert call['native_span']['start']['line'] == 2


@pytest.mark.parametrize('raw', [b'# coding: latin-1\r\n\xe9 = "\xe9"\r\n', b'\xef\xbb\xbfvalue = 1\r\n'])
def test_encoding_and_revision_bound_source(tmp_path, raw):
    file = tmp_path/'a.py'; file.write_bytes(raw)
    data = python_syntax_response('a.py', tmp_path)
    text, encoding = decode_python_source(raw)
    assert data['source_view']['text'] == text
    assert data['source_view']['encoding'] == encoding
    assert data['snapshot']['source_sha256'] == data['source_view']['source_sha256']
    assert data['snapshot']['provider_artifact']['structural_ast']['summary']['syntax_parsed']
    assert data['ast_graph_view']['source_revision'] == python_syntax_response('a.py', tmp_path)['ast_graph_view']['source_revision']
    file.write_bytes(raw+b'\n')
    assert data['ast_graph_view']['source_revision'] != python_syntax_response('a.py', tmp_path)['ast_graph_view']['source_revision']


def test_syntax_errors_are_diagnostics_without_fake_ast(tmp_path):
    (tmp_path/'a.py').write_text('def f(:\n')
    data = python_syntax_response('a.py', tmp_path)
    tree = data['snapshot']['provider_artifact']['structural_ast']
    assert tree['root_ids'] == tree['nodes'] == []
    assert not tree['summary']['syntax_parsed']
    assert tree['diagnostics'][0]['code'] == 'PYTHON_SYNTAX_ERROR'
    assert tree['diagnostics'][0]['span']['start']['line'] == 1
    assert data['ast_graph_view']['nodes'] == []


def test_constants_preserve_values_and_json_compatibility():
    text = 'x = (b"\\xff", ..., 1e1000, 2j, 123456789012345678901234567890)'
    tree = build_python_syntax(text, relative_path='a.py')
    values = [n['fields']['value'] for n in tree['nodes'] if n['kind']=='Constant']
    assert values == [{'python_type':'bytes','hex':'ff'}, {'python_type':'ellipsis'},
                      {'python_type':'float','value':'inf'}, {'python_type':'complex','real':0.0,'imag':2.0},
                      {'python_type':'int','decimal':'123456789012345678901234567890'}]
    json.dumps(tree, allow_nan=False)


def test_large_native_tree_untruncated_and_source_is_not_executed(tmp_path):
    path = tmp_path/'a.py'
    text = 'raise RuntimeError("do not execute")\n' + 'x = x + 1\n' * 2000
    path.write_text(text)
    data = python_syntax_response('a.py', tmp_path)
    count = len(list(ast.walk(ast.parse(text, type_comments=True))))
    assert count > 10000
    assert data['ast_graph_view']['display']['coverage']['total_nodes'] == count
    assert len(data['snapshot']['items']) == count


def test_legacy_python_provider_artifact_unchanged(tmp_path):
    (tmp_path/'a.py').write_text('def outer():\n    def inner():\n        return 1\n    return inner()\n')
    before = build_navigation_snapshot('a.py', tmp_path, include_provider_artifact=True)
    detail = python_syntax_response('a.py', tmp_path)
    after = build_navigation_snapshot('a.py', tmp_path, include_provider_artifact=True)
    assert before == after
    assert 'structural_ast' not in before['provider_artifact']
    assert any(n['name']=='inner' and n['kind']=='FunctionDef' for n in detail['snapshot']['items'])


def test_inventory_reuses_ignore_rules_and_rejects_symlinks(tmp_path):
    (tmp_path/'visible.py').touch(); (tmp_path/'source.as').touch()
    (tmp_path/'ignored.py').touch(); (tmp_path/'.gitignore').write_text('ignored.py\n')
    (tmp_path/'env').mkdir(); (tmp_path/'env'/'hidden.py').touch()
    (tmp_path/'skip').mkdir(); (tmp_path/'skip'/'other.py').touch()
    (tmp_path/'link.py').symlink_to(tmp_path/'visible.py')
    assert python_files(tmp_path, extra_excludes={'skip'}) == ['visible.py']
    assert python_files(tmp_path, query='ignored', use_gitignore=False) == ['ignored.py']
    assert atlas_files(tmp_path) == ['source.as']
    with pytest.raises((OSError, ValueError)): python_syntax_response('link.py', tmp_path)
    with pytest.raises(ValueError): python_syntax_response('../visible.py', tmp_path)
    with pytest.raises(ValueError): python_syntax_response('source.as', tmp_path)


def test_changed_source_rejected_after_parse(tmp_path, monkeypatch):
    from code_analyzer.language_providers.python_provider import PythonLanguageProvider
    path = tmp_path/'a.py'; path.write_text('x=1')
    original = PythonLanguageProvider.analyze_syntax
    def changed(self, *args):
        result = original(self, *args); path.write_text('x=2'); return result
    monkeypatch.setattr(PythonLanguageProvider, 'analyze_syntax', changed)
    with pytest.raises(SourceChangedError): python_syntax_response('a.py', tmp_path)


def test_registered_routes_without_flask(tmp_path, monkeypatch):
    (tmp_path/'a.py').write_text('x=1\n'); (tmp_path/'b.as').touch()
    routes = {}
    class App:
        logger = SimpleNamespace(exception=lambda *a, **k: None)
        def get(self, url):
            return lambda f: routes.setdefault(url, f)
        post = get
    request = SimpleNamespace(args={'limit':'10000'}, data={'path':'a.py'})
    request.get_json = lambda **kw: request.data
    monkeypatch.setitem(sys.modules, 'flask', SimpleNamespace(request=request, jsonify=lambda x:x))
    register_python_syntax_routes(App(), SimpleNamespace(project_root=tmp_path))
    assert routes['/api/python-syntax/files']()['paths'] == ['a.py']
    data = routes['/api/python-syntax/analyze']()
    request.data['source_sha256'] = data['snapshot']['source_sha256']
    assert routes['/api/python-syntax/verify-source']()['relative_path'] == 'a.py'
    (tmp_path/'a.py').write_text('x=2\n')
    assert routes['/api/python-syntax/verify-source']()[1] == 409
    request.data = {'path':'a.py','dialect':{}}
    assert routes['/api/python-syntax/analyze']()[1] == 400
    request.data = {'path':'b.as'}
    assert routes['/api/python-syntax/analyze']()[1] == 400


def test_enormous_hex_literal_is_not_lost_to_decimal_conversion_limit():
    literal = '0x' + 'f' * 6000
    tree = build_python_syntax('x = ' + literal, relative_path='a.py')
    value = next(n['fields']['value'] for n in tree['nodes'] if n['kind']=='Constant')
    assert int(value.get('hex', value.get('decimal')), 0 if 'hex' in value else 10) == int(literal, 16)
    json.dumps(tree, allow_nan=False)
