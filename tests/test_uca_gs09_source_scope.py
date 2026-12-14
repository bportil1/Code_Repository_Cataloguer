"""Scope manifests are provider-aware membership, not parsed content."""
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

from code_analyzer.language_providers.inventory import (
    atlas_files, python_files, provider_inventory, resolve_source_scope,
)
import runpy


def add(root, *paths):
    for relative in paths:
        p = root / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('not parsed')


def scope(root, mode, language='atlas', **kwargs):
    return resolve_source_scope(root, {'mode': mode, 'language': language, **kwargs})


def test_registry_inventory_and_shared_ignore_policy(tmp_path):
    add(tmp_path, 'a.as', 'B.ATL', 'b.atlas', 'x.py', 'pkg/X.PY', 'pkg/child.as',
        'ignored.as', 'ignored.py', 'env/a.as', 'env/a.py', 'custom/a.as', 'custom/a.py',
        '.hidden/a.as', 'build/a.as', 'not.txt')
    (tmp_path / '.gitignore').write_text('ignored.*\n')
    (tmp_path / 'linked').symlink_to(tmp_path / 'pkg', target_is_directory=True)
    (tmp_path / 'link.as').symlink_to(tmp_path / 'a.as')
    (tmp_path / 'empty').mkdir()
    options = {'extra_excludes': {'custom'}}
    result = provider_inventory(tmp_path, **options)
    assert [f['path'] for f in result['files']] == ['a.as', 'B.ATL', 'b.atlas', 'pkg/child.as', 'pkg/X.PY', 'x.py']
    assert result['directories'] == ['.', 'empty', 'pkg']
    assert all(f['provider_id'] == 'code-analyzer.atlas.structural' for f in result['files'] if f['language'] == 'atlas')
    assert atlas_files(tmp_path, **options) == ['a.as', 'B.ATL', 'b.atlas', 'pkg/child.as']
    assert python_files(tmp_path, **options) == ['pkg/X.PY', 'x.py']
    assert atlas_files(tmp_path, query='ignored', use_gitignore=False) == ['ignored.as']
    assert python_files(tmp_path, query='ignored', use_gitignore=False) == ['ignored.py']


def test_single_multiple_and_directory_scopes(tmp_path):
    add(tmp_path, 'root.as', 'a/one.as', 'a/two.atlas', 'a/deep/three.ATL', 'ab/other.as',
        'a/one.py', 'a/deep/two.py')
    (tmp_path / 'empty').mkdir()
    def paths(result):
        assert result['content_verified'] is False
        assert result['file_count'] == len(result['files'])
        return [f['path'] for f in result['files']]
    assert paths(scope(tmp_path, 'single', paths=['root.as'])) == ['root.as']
    assert paths(scope(tmp_path, 'multiple', paths=['root.as', 'a/deep/three.ATL'])) == ['a/deep/three.ATL', 'root.as']
    assert paths(scope(tmp_path, 'directory', directory='a')) == ['a/one.as', 'a/two.atlas']
    assert paths(scope(tmp_path, 'recursive', directory='a')) == ['a/deep/three.ATL', 'a/one.as', 'a/two.atlas']
    assert paths(scope(tmp_path, 'recursive', 'python', directory='a')) == ['a/deep/two.py', 'a/one.py']
    assert paths(scope(tmp_path, 'directory', directory='.')) == ['root.as']
    assert paths(scope(tmp_path, 'recursive', directory='.')) == paths(scope(tmp_path, 'repository'))
    assert paths(scope(tmp_path, 'directory', directory='empty')) == []
    assert paths(scope(tmp_path, 'repository')) == ['a/deep/three.ATL', 'a/one.as', 'a/two.atlas', 'ab/other.as', 'root.as']


def test_selection_identity_is_deterministic_but_not_a_content_revision(tmp_path):
    add(tmp_path, 'b.as', 'a.as')
    first = scope(tmp_path, 'multiple', paths=['b.as', 'a.as'])
    assert first == scope(tmp_path, 'multiple', paths=['a.as', 'b.as'])
    (tmp_path / 'a.as').write_text('different')
    assert first == scope(tmp_path, 'multiple', paths=['a.as', 'b.as'])
    before = scope(tmp_path, 'repository')
    add(tmp_path, 'c.as')
    assert before['selection_id'] != scope(tmp_path, 'repository')['selection_id']
    assert first == scope(tmp_path, 'multiple', paths=['a.as', 'b.as'])
    (tmp_path / 'a.as').unlink()
    with pytest.raises(ValueError, match='unavailable'):
        scope(tmp_path, 'multiple', paths=['a.as', 'b.as'])


@pytest.mark.parametrize('mode,kwargs', [
    ('multiple', {'paths': []}), ('multiple', {'paths': ['a.as', 'a.as']}),
    ('single', {'paths': ['a.as', 'b.as']}), ('single', {'paths': ['../a.as']}),
    ('single', {'paths': ['/a.as']}), ('single', {'paths': ['./a.as']}),
    ('single', {'paths': ['a.py']}), ('single', {'paths': ['link.as']}),
    ('single', {'paths': ['ignored.as']}), ('directory', {'directory': 'linked'}),
    ('recursive', {'directory': '..'}), ('recursive', {'directory': 'missing'}),
    ('directory', {'directory': '.venv'}), ('repository', {'query': 'a'}),
    ('multiple', {'paths': 'a.as'}), ('recursive', {'directory': None}),
])
def test_reject_invalid_or_unavailable_scope(tmp_path, mode, kwargs):
    add(tmp_path, 'a.as', 'b.as', 'a.py', 'ignored.as', '.venv/a.as', 'dir/sub.as')
    (tmp_path / '.gitignore').write_text('ignored.as\n')
    (tmp_path / 'link.as').symlink_to(tmp_path / 'a.as')
    (tmp_path / 'linked').symlink_to(tmp_path / 'dir', target_is_directory=True)
    with pytest.raises(ValueError):
        scope(tmp_path, mode, **kwargs)


def test_large_scope_not_limited_by_inventory_page_size(tmp_path):
    folder = tmp_path / 'sources'; folder.mkdir()
    for i in range(5101):
        (folder / f'{i:05}.as').touch()
    manifest = scope(tmp_path, 'recursive', directory='sources')
    assert manifest['file_count'] == 5101
    assert manifest['files'][-1]['path'] == 'sources/05100.as'
    selected = scope(tmp_path, 'multiple', paths=[f['path'] for f in manifest['files']])
    assert selected['files'] == manifest['files']


def test_scope_endpoint_uses_active_root_and_policy(tmp_path, monkeypatch):
    a, b = tmp_path / 'a', tmp_path / 'b'
    add(a, 'one.as', 'skip/two.as'); add(b, 'three.as')
    routes = {}
    class App:
        def post(self, url):
            return lambda f: routes.setdefault(url, f)
    request = SimpleNamespace(data={'mode':'repository', 'language':'atlas'})
    request.get_json = lambda **kw: request.data
    monkeypatch.setitem(sys.modules, 'flask', SimpleNamespace(request=request, jsonify=lambda x:x))
    analyzer = SimpleNamespace(project_root=a)
    register = runpy.run_path(str(Path(__file__).parents[1] / "code_analyzer/web/source_scope_routes.py"))["register_source_scope_routes"]
    register(App(), analyzer, extra_excludes={"skip"})
    endpoint = routes['/api/source-scope/resolve']
    assert [f['path'] for f in endpoint()['files']] == ['one.as']
    analyzer.project_root = b
    assert [f['path'] for f in endpoint()['files']] == ['three.as']
    request.data = {'mode':'repository', 'language':'unknown'}
    body, status = endpoint()
    assert status == 400 and 'Unsupported' in body['error']
    request.data = None
    assert endpoint()[1] == 400
