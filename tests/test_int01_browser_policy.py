"""03D.4: local resources, source evidence and report compatibility."""
from __future__ import annotations

import json
import re
import socket
from html.parser import HTMLParser
from pathlib import Path

import pytest

from code_analyzer import CodeAnalyzer
from code_analyzer.browser_policy import render_catalog_page
from code_analyzer.catalog.report_builder import build_report

WEB = Path(__file__).resolve().parents[1] / "code_analyzer" / "web"


class ReportParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def render(catalog, **kwargs):
    return render_catalog_page(
        (WEB / "templates/report.html").read_text(),
        css="body { color: black }", scripts=["window.first = true;", "window.second = true;"],
        catalog=catalog, **kwargs,
    )


def directives(policy):
    return dict((item.split()[0], item.split()[1:]) for item in policy.split("; "))


@pytest.mark.parametrize("standalone", [False, True])
def test_policy_preserves_local_resources_and_denies_external_origins(standalone):
    html, policy = render({}, static_export=standalone)
    values = directives(policy)
    assert values["default-src"] == ["'none'"]
    assert values["connect-src"] == ["'none'" if standalone else "'self'"]
    assert values["form-action"] == ["'none'" if standalone else "'self'"]
    for key in ("base-uri", "object-src", "frame-src", "worker-src"):
        assert values[key] == ["'none'"]
    assert values["style-src"] == ["'self'", "'unsafe-inline'"]
    assert values["img-src"] == ["'self'", "blob:", "data:"]
    assert values["font-src"] == ["'self'"]
    assert len(values["script-src"]) == 2
    assert values["script-src"][0] == "'self'"
    assert "'unsafe-inline'" not in values["script-src"]
    nonce = values["script-src"][1].removeprefix("'nonce-").removesuffix("'")
    assert len(nonce) >= 32
    tags = ReportParser(html).tags
    scripts = [attrs for tag, attrs in tags if tag == "script"]
    assert scripts == [{"nonce": nonce}] * 3
    if standalone:
        meta = next(i for i, (tag, attrs) in enumerate(tags)
                    if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy")
        assert tags[meta][1]["content"] == policy
        assert meta < next(i for i, (tag, _) in enumerate(tags) if tag == "link")
    else:
        assert not any(attrs.get("http-equiv") == "Content-Security-Policy" for _, attrs in tags)
    _, other_policy = render({})
    assert directives(other_policy)["script-src"] != values["script-src"]


def test_catalog_data_is_not_reinterpreted_as_html_or_template_tokens():
    raw = {
        "source": "<!--<script></script><img src='https://example.invalid/a'>"
                  "/*__CATALOG_JS__*/ /*__CATALOG_DATA__*/ </main>",
        "unicode": "π, naïve, 日本語",
    }
    html, _ = render(raw, controls="<dialog id='local-controls'></dialog>")
    match = re.search(r"window\.CODEBASE_CATALOG = (.*);\n", html)
    assert match is not None
    assert json.loads(match.group(1)) == raw
    assert "<" not in match.group(1)
    tags = ReportParser(html).tags
    assert not any(tag == "img" for tag, _ in tags)
    assert sum(tag == "dialog" for tag, _ in tags) == 1
    assert sum(tag == "script" for tag, _ in tags) == 3


def test_local_repository_analysis_and_report_need_no_network(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Local analysis must not use DNS or external connections")
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setenv("PAH_MODULE_INSTANCE_ID", "test-owner")
    monkeypatch.setenv("PAH_LOCAL_ONLY", "1")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "source.py").write_text("def a():\n    return b()\ndef b():\n    return 1\n")
    analyzer = CodeAnalyzer(repo)
    catalog = analyzer.catalog()
    functions = [node_id for node_id, node in catalog.nodes.items() if node.node_type == "function"]
    assert len(functions) == 2
    assert analyzer.similarity_matrix().summary.function_count == 2
    assert analyzer.call_network(functions[0])["nodes"]
    report = build_report(repo, tmp_path / "report.html")
    tags = ReportParser(report.read_text()).tags
    assert any(attrs.get("http-equiv") == "Content-Security-Policy" for _, attrs in tags)


def test_live_report_headers_and_local_api(tmp_path, monkeypatch):
    pytest.importorskip("flask")
    from code_analyzer.web.app import create_app

    (tmp_path / "source.py").write_text("def f():\n    return 1\n")
    # The owner has no external executor: both host modes keep browser assets local.
    for permission in ("0", "1"):
        monkeypatch.setenv("PAH_EXTERNAL_POLICY_ALLOW", permission)
        client = create_app(tmp_path).test_client()
        response = client.get("/")
        assert response.status_code == 200
        policy = directives(response.headers["Content-Security-Policy"])
        assert policy["connect-src"] == ["'self'"]
        assert response.headers["X-DNS-Prefetch-Control"] == "off"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert "no-store" in response.headers["Cache-Control"]
        nonce = policy["script-src"][1][7:-1]
        scripts = [attrs for tag, attrs in ReportParser(response.get_data(as_text=True)).tags if tag == "script"]
        assert scripts == [{"nonce": nonce}] * 7
        assert client.get("/api/catalog").status_code == 200
