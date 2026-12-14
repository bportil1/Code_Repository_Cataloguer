"""Standalone package assets are explicit, local and fail visibly."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_report_exposes_opt_in_workbench_and_preserves_owner_exports():
    html = (ROOT / 'code_analyzer/web/templates/report.html').read_text()
    js = (ROOT / 'code_analyzer/web/static/repository_map.js').read_text()
    assert '<option value="classic" selected>Classic</option>' in html
    assert 'id="repository-map-shared" hidden' in html
    assert 'id="repository-map-edge-inspector"' in html
    for value in ('json', 'csv', 'graphml', 'dot'):
        assert f'<option value="{value}">' in html
    loader = (ROOT / 'code_analyzer/web/static/shared_graph_loader.js').read_text()
    assert 'import("/pah-shared/interactive_graph_view.mjs")' in loader
    assert 'link.href = "/pah-shared/interactive_graph_view.css"' in loader
    assert 'window.CodeAnalyzerSharedGraph.load()' in js
    assert 'url.searchParams.set("map_renderer", mapState.renderer)' in js


def test_standalone_shared_graph_assets_are_allowlisted_and_fail_closed(tmp_path, monkeypatch):
    pytest.importorskip('flask')
    shared = pytest.importorskip('pah_shared')
    from code_analyzer.web.app import create_app
    client = create_app(tmp_path, use_gitignore=False).test_client()
    for name, mime in [('interactive_graph_view.mjs', 'text/javascript'), ('interactive_graph_view.css', 'text/css')]:
        response = client.get(f'/pah-shared/{name}')
        assert response.status_code == 200
        assert response.mimetype == mime
        assert response.data == shared.static_asset(name).read_bytes()
        assert response.headers['Cache-Control'] == 'no-cache'
    assert client.get('/pah-shared/not-approved.js').status_code == 404
    def missing(_):
        raise ValueError('asset unavailable')
    monkeypatch.setattr(shared, 'static_asset', missing)
    assert client.get('/pah-shared/interactive_graph_view.mjs').status_code == 503
    assert client.get('/pah-shared/interactive_graph_view.css').status_code == 503
    assert client.get('/pah-shared/not-approved.js').status_code == 404
