"""Register all provider routes on the same app, as the native server does."""
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import pytest


WEB = Path(__file__).resolve().parents[1] / "code_analyzer/web"


def test_provider_routes_have_distinct_endpoint_names(tmp_path, monkeypatch):
    routes = {}
    endpoints = {}

    class App:
        def get(self, url):
            def register(fn):
                assert fn.__name__ not in endpoints, fn.__name__
                endpoints[fn.__name__] = fn
                routes[url] = fn
                return fn
            return register
        post = get

    monkeypatch.setitem(sys.modules, "flask", SimpleNamespace(jsonify=lambda x: x, request=None))
    app = App()
    analyzer = SimpleNamespace(project_root=tmp_path)
    for provider in ("atlas", "python_syntax", "source_scope"):
        runpy.run_path(str(WEB / f"{provider}_routes.py"))[f"register_{provider}_routes"](app, analyzer)
    assert routes["/api/python-syntax/analyze"] is not routes["/api/source-scope/analyze"]


def test_native_flask_application_registers_both_analysis_routes(tmp_path):
    pytest.importorskip("flask")
    from code_analyzer.web.app import create_app
    (tmp_path / "sample.py").write_text("x = 1\n")
    app = create_app(tmp_path)
    rules = {rule.rule: rule.endpoint for rule in app.url_map.iter_rules()}
    assert rules["/api/python-syntax/analyze"] != rules["/api/source-scope/analyze"]
    with app.test_client() as client:
        assert client.get("/api/repository/current").status_code == 200
        assert client.get("/").status_code == 200
