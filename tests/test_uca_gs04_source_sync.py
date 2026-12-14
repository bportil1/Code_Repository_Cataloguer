"""Verified source evidence for linked graph/table selections, no new size ceilings."""
from hashlib import sha256
import sys
from types import SimpleNamespace

import pytest

from code_analyzer.language_providers.navigation import SourceChangedError, verify_source_revision
from pathlib import Path
import runpy


def test_verified_source_bytes_and_large_revision(tmp_path):
    raw = b'X' * (8 * 1024 * 1024 + 1)
    path = tmp_path / 'large.as'
    path.write_bytes(raw)
    digest = sha256(raw).hexdigest()
    assert verify_source_revision('large.as', tmp_path, digest) is None
    assert verify_source_revision('large.as', tmp_path, digest, capture=True) == raw
    path.write_bytes(raw[:-1] + b'Y')
    with pytest.raises(SourceChangedError):
        verify_source_revision('large.as', tmp_path, digest)


def test_revision_checks_are_provider_neutral_and_confined(tmp_path):
    path = tmp_path / 'module.py'
    path.write_bytes(b'def f():\n    pass\n')
    digest = sha256(path.read_bytes()).hexdigest()
    assert verify_source_revision('module.py', tmp_path, digest) is None
    (tmp_path / 'alias.py').symlink_to(path)
    for invalid in ('alias.py', '../module.py', str(path)):
        with pytest.raises((OSError, ValueError)):
            verify_source_revision(invalid, tmp_path, digest, capture=True)
    with pytest.raises(ValueError):
        verify_source_revision('module.py', tmp_path, 'wrong')


@pytest.fixture
def handlers(tmp_path, monkeypatch):
    routes = {}
    request = SimpleNamespace(get_json=lambda **kw: None)
    class App:
        logger = SimpleNamespace(exception=lambda *a, **k: None)
        def post(self, path):
            def register(func):
                routes[path] = func
                return func
            return register
        get = post
    monkeypatch.setitem(sys.modules, 'flask', SimpleNamespace(request=request, jsonify=lambda data: data))
    register = runpy.run_path(str(Path(__file__).parents[1] / "code_analyzer/web/atlas_routes.py"))["register_atlas_routes"]
    register(App(), SimpleNamespace(project_root=tmp_path))
    def call(route, payload):
        request.get_json = lambda **kw: payload
        return routes['/api/atlas/' + route]()
    return call


@pytest.mark.parametrize('raw, encoding, decoded', [
    (b'\xef\xbb\xbfTEST A$\r\nEND$\r', 'utf-8-sig', 'TEST A$\r\nEND$\r'),
    ('TEST 😀$\r\nMEASURE VOLTAGE$'.encode(), 'utf-8', 'TEST 😀$\r\nMEASURE VOLTAGE$'),
    (b'TEST caf\xe9$\rEND$', 'cp1252', 'TEST café$\rEND$'),
    ('TEST A$\r\nEND$'.encode('utf-16'), 'utf-16', 'TEST A$\r\nEND$'),
    (b'', 'utf-8', ''),
])
def test_analysis_returns_exact_decoded_source_and_matching_spans(tmp_path, handlers, raw, encoding, decoded):
    path = tmp_path / 'input.as'
    path.write_bytes(raw)
    result = handlers('analyze', {'path': 'input.as'})
    digest = sha256(raw).hexdigest()
    assert result['source_view'] == {'relative_path':'input.as', 'source_sha256':digest, 'encoding':encoding, 'text':decoded}
    artifact = result['snapshot']['provider_artifact']
    for statement in artifact['statements']:
        span = statement['span']
        assert decoded[span['start']['offset']:span['end']['offset']] == statement['text']
    assert handlers('verify-source', {'path':'input.as','source_sha256':digest}) == {'relative_path':'input.as','source_sha256':digest}
    path.write_bytes(raw + b' ')
    assert handlers('verify-source', {'path':'input.as','source_sha256':digest})[1] == 409
    path.unlink()
    assert handlers('verify-source', {'path':'input.as','source_sha256':digest})[1] == 409


def test_source_route_rejects_invalid_scope_and_mismatched_parse(tmp_path, handlers, monkeypatch):
    from code_analyzer.language_providers import navigation
    (tmp_path / 'sample.as').write_bytes(b'END$')
    (tmp_path / 'alias.as').symlink_to(tmp_path / 'sample.as')
    digest = sha256(b'END$').hexdigest()
    for invalid in ['../sample.as', 'alias.as', 'x.py', str(tmp_path / 'sample.as')]:
        assert handlers('verify-source', {'path':invalid,'source_sha256':digest})[1] == 400
    original = navigation.build_navigation_snapshot
    def wrong(*args, **kwargs):
        result = original(*args, **kwargs)
        result['provider_artifact']['source']['decoded_text_sha256_utf8'] = '0'*64
        return result
    monkeypatch.setattr(navigation, 'build_navigation_snapshot', wrong)
    assert handlers('analyze', {'path':'sample.as'})[1] == 409


def test_explicit_dialect_route_controls_full_graph_and_rejects_invalid_config(tmp_path, handlers):
    (tmp_path / 'sample.as').write_text('TEST A;MEASURE VOLTAGE;END;')
    result = handlers('analyze', {'path':'sample.as','dialect':{'profile':'semicolon'}})
    assert result['snapshot']['provider_artifact']['summary']['terminated_count'] == 3
    assert len(result['graph_view']['nodes']) == 4
    assert len(result['graph_view']['edges']) == 3
    assert result['source_view']['text'] == 'TEST A;MEASURE VOLTAGE;END;'
    for invalid in [None, [], {'profile':'bad'}, {'strict': 'true'}, {'line_comments':['$']}]:
        error, status = handlers('analyze', {'path':'sample.as','dialect':invalid})
        assert status == 400 and 'error' in error
    default = handlers('analyze', {'path':'sample.as'})
    assert default['snapshot']['provider_artifact']['summary']['terminated_count'] == 0
