"""Read-only graph-view@1 projection of Code Analyzer call-network artifacts.

The analyzer owns source records and traversal semantics. Shared coverage refers
only to the supplied network snapshot, not the repository or runtime calls.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

SCHEMA = "pah-shared.graph-view@1"
GRAPH_ROLE = "code_analyzer.reachable_call_network"


def _revision(network: Mapping[str, Any]) -> str:
    # Include evidence, metadata, ordering and traversal, not just topology.
    # ASCII JSON also provides deterministic encoding for Unicode source IDs.
    try:
        encoded = json.dumps(dict(network), sort_keys=True, ensure_ascii=True,
                             separators=(",", ":"), allow_nan=False).encode("ascii")
    except (TypeError, ValueError) as exc:
        raise ValueError("Call network must be a finite JSON artifact") from exc
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def shared_call_network_graph(
    network: Mapping[str, Any],
    positions: Mapping[str, tuple[float, float]] | None = None,
    *,
    title: str = "Call network",
) -> dict[str, Any]:
    """Return the current graph-view@1 contract (replaces the unused graph@1 pilot).

    Recorded positions are optional but, if supplied, must cover every node.
    Without positions the renderer supplies a presentation-only circular layout.
    Node IDs are original IDs; parallel edges get snapshot-local IDs indexed by
    original edge order. No count or string-length caps are applied. Keep the
    owner network to resolve original evidence and traversal completeness.
    """
    if not isinstance(network, Mapping) or network.get("schema_version") != 1 or network.get("graph_type") != "reachable_call_network":
        raise ValueError("Expected Code Analyzer reachable_call_network schema v1")
    if positions is not None and not isinstance(positions, Mapping):
        raise ValueError("positions must be an explicit node-id mapping")
    if not isinstance(title, str):
        raise ValueError("Invalid graph title")
    raw_nodes, raw_edges = network.get("nodes"), network.get("edges")
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise ValueError("Network nodes and edges must be lists")
    nodes = []
    seen = set()
    for raw in raw_nodes:
        if not isinstance(raw, Mapping):
            raise ValueError("Invalid call-network node")
        node_id = raw.get("id")
        if not isinstance(node_id, str) or not node_id or node_id in seen:
            raise ValueError("Invalid or duplicate call-network node ID")
        kind = raw.get("node_type")
        if kind not in ("function", "method"):
            raise ValueError("Call-network node must be a function or method")
        label = raw.get("qualified_name") or raw.get("name") or node_id
        if not isinstance(label, str):
            raise ValueError("Invalid node label")
        node = {"id": node_id, "label": label, "kind": kind, "group": kind}
        if positions is not None:
            if node_id not in positions:
                raise ValueError(f"Missing explicit position for {node_id}")
            pair = positions[node_id]
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError(f"Invalid display position for {node_id}")
            try:
                valid = all(not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) for v in pair)
            except OverflowError:
                valid = False
            if not valid:
                raise ValueError(f"Invalid display position for {node_id}")
            node["position"] = {"x": float(pair[0]), "y": float(pair[1])}
        nodes.append(node)
        seen.add(node_id)
    edges = []
    for index, raw in enumerate(raw_edges):
        if not isinstance(raw, Mapping) or raw.get("relationship_type") != "calls":
            raise ValueError("Only existing resolved call edges are supported")
        source, target = raw.get("source_id"), raw.get("target_id")
        if not isinstance(source, str) or not isinstance(target, str) or source not in seen or target not in seen:
            raise ValueError("Call edge endpoint absent from network")
        edges.append({"id": f"call-{index}", "source": source, "target": target,
                      "directed": True, "traceable": True, "label": "calls", "kind": "calls"})
    revision = _revision(network)
    traversal = network.get("traversal")
    complete = traversal.get("complete") if isinstance(traversal, Mapping) else None
    qualifier = ("recorded traversal complete" if complete is True else
                 "recorded traversal incomplete" if complete is False else "traversal completeness unknown")
    return {
        "schema": SCHEMA,
        "view_id": f"code-analyzer:call-network:{revision}",
        "source_revision": revision,
        "graph_role": GRAPH_ROLE,
        "title": f"{title} — supplied static calls ({qualifier})",
        "nodes": nodes,
        "edges": edges,
        "display": {
            "layout": "recorded" if positions is not None else "circular",
            "coverage": {"scope": "exhaustive", "total_nodes": len(nodes), "total_edges": len(edges)},
        },
    }


def call_network_presentation(network: Mapping[str, Any]) -> dict[str, Any]:
    """Pair a revision-bound presentation with its untouched owner snapshot.

    The edge index is explicitly snapshot-local. Use only with this network and
    the matching view_id/source_revision. It is not a persistent AST edge ID.
    """
    snapshot = copy.deepcopy(dict(network))
    view = shared_call_network_graph(snapshot)
    return {
        "schema": "code-analyzer.call-network-presentation@1",
        "network": snapshot,
        "graph_view": view,
        "coverage_basis": "supplied_network_snapshot",
        "edge_index_by_id": {edge["id"]: i for i, edge in enumerate(view["edges"])},
    }
