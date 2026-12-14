"""Read-only presentation of the ATLAS provider's original candidate graph.

No control-flow or semantic inference occurs here. Coverage is exhaustive only
relative to the supplied single-file artifact, and IDs remain artifact-local.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from hashlib import sha256
import json
from typing import Any

from .language_providers._atlas_engine.analysis import ANALYSIS_SCHEMA

GRAPH_ROLE = "code_analyzer.atlas_candidate_graph"


def atlas_graph_view(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    artifact = snapshot.get("provider_artifact")
    if (snapshot.get("language") != "atlas" or not isinstance(artifact, Mapping)
            or artifact.get("schema") != ANALYSIS_SCHEMA
            or snapshot.get("source_revision_verified") is not True):
        raise ValueError("Expected a source-verified ATLAS analysis artifact")
    graph = artifact.get("graph")
    if not isinstance(graph, Mapping):
        raise ValueError("ATLAS graph missing")
    raw_nodes, raw_edges = graph.get("nodes"), graph.get("edges")
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise ValueError("ATLAS graph nodes and edges must be lists")
    path, digest = snapshot.get("relative_path"), snapshot.get("source_sha256")
    if not isinstance(path, str) or not path or not isinstance(digest, str) or not digest:
        raise ValueError("ATLAS source identity missing")

    seen = {}
    groups = defaultdict(list)
    kinds = ["statement", "operation_candidate", "symbol_candidate", "reference_candidate"]
    for raw in raw_nodes:
        if not isinstance(raw, Mapping):
            raise ValueError("Invalid ATLAS graph node")
        node_id, kind = raw.get("id"), raw.get("kind")
        if not isinstance(node_id, str) or not node_id or node_id in seen:
            raise ValueError("Invalid or duplicate ATLAS graph node ID")
        if kind not in kinds or not isinstance(raw.get("statement_id"), str):
            raise ValueError("Invalid ATLAS graph node kind or statement identity")
        seen[node_id] = raw
        groups[raw["statement_id"]].append(raw)
    # Place candidate entities beside their owning statement in separate lanes.
    # These are presentation coordinates only, never new scientific relations.
    positions = {}
    row = 70
    for statement, records in groups.items():
        if statement not in seen or seen[statement]["kind"] != "statement" or seen[statement]["statement_id"] != statement:
            raise ValueError("ATLAS graph has an absent or invalid owning statement")
        counts = Counter()
        for raw in records:
            kind = raw["kind"]
            positions[raw["id"]] = {"x": 180 + kinds.index(kind) * 320,
                                    "y": row + counts[kind] * 100}
            counts[kind] += 1
        row += max(counts.values()) * 100
    palette = {"statement": ("#e9f4fc", "#578bb0"),
               "operation_candidate": ("#e9f6f2", "#4e9b87"),
               "symbol_candidate": ("#f0edfc", "#8c81bf"),
               "reference_candidate": ("#fff7e8", "#ae7c28")}
    nodes = []
    for raw in raw_nodes:
        node_id, kind = raw["id"], raw["kind"]
        label = raw.get("name") or node_id
        if not isinstance(label, str):
            raise ValueError("Invalid ATLAS node label")
        fill, stroke = palette[kind]
        nodes.append({"id": node_id, "label": label, "kind": kind, "group": kind,
                      "position": positions[node_id], "presentation": {"fill": fill, "stroke": stroke,
                      "tooltip": f"{label} ({kind}; {node_id}; unverified)"}})
    edges = []
    edge_ids = set()
    for raw in raw_edges:
        if not isinstance(raw, Mapping):
            raise ValueError("Invalid ATLAS graph relationship")
        edge_id, source, target, kind = (raw.get(key) for key in ("id", "source", "target", "relationship"))
        if not isinstance(edge_id, str) or not edge_id or edge_id in edge_ids:
            raise ValueError("Invalid or duplicate ATLAS graph edge ID")
        if not isinstance(source, str) or not isinstance(target, str) or source not in seen or target not in seen:
            raise ValueError("ATLAS graph edge endpoint absent from artifact")
        if not isinstance(kind, str) or not kind:
            raise ValueError("Invalid ATLAS graph relationship type")
        edge_ids.add(edge_id)
        # Direction reflects the recorded association, not execution or causation.
        # Disable shared trace semantics until a validated flow lens is supplied.
        sequence = kind == "adjacent_in_source"
        edges.append({"id": edge_id, "source": source, "target": target,
                      "directed": True, "traceable": False, "kind": kind,
                      "label": "source order" if sequence else kind.replace("_", " "),
                      "presentation": {"stroke": "#748da8" if sequence else "#9a6a12", "dashed": not sequence}})
    # Bind selections to the exact artifact, including evidence and configuration,
    # rather than merely to a topology or a file-local node ID.
    identity = {"path": path, "source_sha256": digest, "artifact": artifact}
    encoded = json.dumps(identity, sort_keys=True, ensure_ascii=True,
                         separators=(",", ":"), allow_nan=False).encode("ascii")
    revision = "sha256:" + sha256(encoded).hexdigest()
    return {"schema": "pah-shared.graph-view@1",
            "view_id": f"code-analyzer:atlas:{revision}", "source_revision": revision,
            "graph_role": GRAPH_ROLE,
            "title": f"{path} — structural candidates (not execution flow)",
            "nodes": nodes, "edges": edges,
            "display": {"layout": "recorded", "coverage": {"scope": "exhaustive",
                        "total_nodes": len(nodes), "total_edges": len(edges)}}}
