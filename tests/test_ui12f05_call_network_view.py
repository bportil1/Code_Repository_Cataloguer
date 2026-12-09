"""Owner snapshot and actual shared graph-view@1 interoperability."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from code_analyzer.shared_call_graph_pilot import (
    call_network_presentation, shared_call_network_graph,
)
from test_repository_network import _network_project


def network_fixture(n=2, e=2):
    ids = [f"function:{i}:" + "long_" * 60 for i in range(n)]
    return {
        "schema_version": 1,
        "graph_type": "reachable_call_network",
        "focus_id": ids[0],
        "traversal": {"complete": False, "requested_depth": 1},
        "nodes": [{"id": id_, "node_type": "function", "qualified_name": id_,
                   "path": "private/source.py", "line_start": i + 1} for i, id_ in enumerate(ids)],
        "edges": [{"source_id": ids[i % n], "target_id": ids[(i+1) % n],
                   "relationship_type": "calls", "evidence": {"line": i+1},
                   "metadata": {"ordinal": i}} for i in range(e)],
    }


def test_owner_bundle_preserves_parallel_edges_and_isolated_snapshot():
    network = network_fixture()
    network["edges"][1].update(source_id=network["edges"][0]["source_id"],
                               target_id=network["edges"][0]["target_id"])
    before = copy.deepcopy(network)
    bundle = call_network_presentation(network)
    view = bundle["graph_view"]
    assert bundle["network"] == network == before
    assert bundle["coverage_basis"] == "supplied_network_snapshot"
    assert view["display"]["layout"] == "circular"
    assert view["nodes"][0]["id"] == network["nodes"][0]["id"]
    assert len(view["nodes"][0]["label"]) > 240
    for edge in view["edges"]:
        original = bundle["network"]["edges"][bundle["edge_index_by_id"][edge["id"]]]
        assert (edge["source"], edge["target"]) == (original["source_id"], original["target_id"])
        assert "evidence" not in edge and "metadata" not in edge
    assert bundle["network"]["edges"][1]["evidence"]["line"] == 2
    assert shared_call_network_graph(network)["source_revision"] == view["source_revision"]
    network["edges"][1]["evidence"]["line"] = 900
    assert bundle["network"] == before
    assert shared_call_network_graph(network)["source_revision"] != view["source_revision"]
    assert shared_call_network_graph(network)["view_id"] != view["view_id"]


def test_coverage_not_a_repository_completeness_claim():
    network = network_fixture()
    network["summary"] = {"repository_function_count": 50}
    view = shared_call_network_graph(network)
    assert view["display"]["coverage"] == {"scope": "exhaustive", "total_nodes": 2, "total_edges": 2}
    assert "supplied static calls" in view["title"]
    assert "incomplete" in view["title"]
    network["traversal"]["complete"] = True
    assert "recorded traversal complete" in shared_call_network_graph(network)["title"]
    network.pop("traversal")
    assert "completeness unknown" in shared_call_network_graph(network)["title"]


def test_reject_non_finite_or_non_json_evidence_and_invalid_endpoints():
    network = network_fixture()
    network["edges"][0]["evidence"]["line"] = float("nan")
    with pytest.raises(ValueError, match="finite JSON"):
        shared_call_network_graph(network)
    network = network_fixture()
    network["edges"][0]["target_id"] = []
    with pytest.raises(ValueError, match="endpoint absent"):
        shared_call_network_graph(network)
    with pytest.raises(ValueError, match="Invalid display position"):
        shared_call_network_graph(network_fixture(), {id_["id"]: (10**400, 0) for id_ in network["nodes"]})


def test_actual_shared_validator_accepts_uncapped_owner_graph():
    shared = os.environ.get("PAH_SHARED_GRAPH_MODULE")
    if not shared:
        sibling = Path(__file__).resolve().parents[2] / "PAH_Shared/src/pah_shared/static/interactive_graph_view.mjs"
        shared = str(sibling) if sibling.is_file() else None
    if not shared or not shutil.which("node"):
        pytest.skip("Set PAH_SHARED_GRAPH_MODULE to the local updated shared renderer; Node required")
    view = shared_call_network_graph(network_fixture(5101, 15101))
    assert len(view["nodes"]) == 5101 and len(view["edges"]) == 15101
    script = """
        import fs from 'node:fs';
        import {pathToFileURL} from 'node:url';
        import assert from 'node:assert/strict';
        const {validateInteractiveGraphView, interactiveGraphLayout} = await import(pathToFileURL(process.argv[1]));
        const raw = JSON.parse(fs.readFileSync(0, 'utf8'));
        const normalized = validateInteractiveGraphView(raw);
        assert.equal(normalized.nodes.length, 5101);
        assert.equal(normalized.edges.length, 15101);
        assert.equal(normalized.nodes[0].id, raw.nodes[0].id);
        assert.equal(normalized.nodes[0].label, raw.nodes[0].label);
        assert.equal(normalized.edges[15100].id, 'call-15100');
        assert.equal(interactiveGraphLayout(raw).size, 5101);
    """
    subprocess.run(["node", "--input-type=module", "-e", script, str(Path(shared).resolve())],
                   input=json.dumps(view), text=True, check=True)


def test_public_api_builds_one_owner_snapshot(tmp_path, monkeypatch):
    analyzer, ids = _network_project(tmp_path)
    original = analyzer.call_network
    calls = []
    def counted(*args, **kwargs):
        calls.append((args, kwargs))
        return original(*args, **kwargs)
    monkeypatch.setattr(analyzer, "call_network", counted)
    bundle = analyzer.call_network_view(ids["alpha"], depth=2, include_incoming=False)
    assert len(calls) == 1
    assert bundle["network"] == original(ids["alpha"], depth=2, include_incoming=False)
    assert bundle["network"]["traversal"]["complete"] is False
    assert bundle["graph_view"]["display"]["coverage"]["total_nodes"] == 3
    assert bundle["graph_view"]["nodes"][0]["id"] == ids["alpha"]


def test_standalone_route_is_opt_in_and_legacy_endpoint_unchanged(tmp_path):
    pytest.importorskip("flask")
    from code_analyzer.web.app import create_app
    _, ids = _network_project(tmp_path)
    client = create_app(tmp_path, use_gitignore=False).test_client()
    args = {"focus_id": ids["alpha"], "depth": 2, "include_incoming": False}
    owner = client.post("/api/repository/network", json=args).get_json()
    response = client.post("/api/repository/network/view", json=args)
    assert response.status_code == 200
    bundle = response.get_json()
    assert bundle["network"] == owner
    assert bundle["graph_view"]["schema"] == "pah-shared.graph-view@1"
    for bad in ([], {**args, "include_outgoing": "false"}, {**args, "depth": 0.5}, {**args, "depth": True}, {**args, "focus_id": []}):
        assert client.post("/api/repository/network/view", json=bad).status_code == 400
