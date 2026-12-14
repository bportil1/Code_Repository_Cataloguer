"""Common parent-linked syntax tree projection, independent of language grammar."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .language_providers.contracts import SYNTAX_TREE_SCHEMA
GRAPH_ROLE = "code_analyzer.syntax_tree"


def syntax_tree_graph_view(tree: Mapping[str, Any], *, relative_path: str, source_revision: str) -> dict:
    """Project a preorder forest without recursion or a node/depth ceiling.

    A structural containment edge never expresses a control transfer. Parents
    must precede children; this also rejects cycles and dangling references.
    """
    if tree.get("schema") != SYNTAX_TREE_SCHEMA or not isinstance(tree.get("nodes"), list):
        raise ValueError("Expected a canonical syntax tree")
    if not relative_path or not source_revision:
        raise ValueError("Syntax tree requires source identity")
    seen: dict[str, tuple[int, int, int]] = {}
    roots = []
    nodes = []
    edges = []
    palette = {"block_candidate": ("#e9f6f2", "#4e9b87"),
               "statement": ("#e9f4fc", "#578bb0"),
               "punctuation_group": ("#f0edfc", "#8c81bf"),
               "token": ("#fff7e8", "#ae7c28")}
    for index, raw in enumerate(tree["nodes"]):
        if not isinstance(raw, Mapping):
            raise ValueError("Invalid syntax node")
        node_id, parent, kind, label = (raw.get(key) for key in ("id", "parent_id", "kind", "name"))
        if (not isinstance(node_id, str) or not node_id or node_id in seen
                or not isinstance(kind, str) or not kind or not isinstance(label, str)):
            raise ValueError("Invalid or duplicate syntax node")
        try:
            start = raw["span"]["start"]["offset"]
            end = raw["span"]["end"]["offset"]
        except (TypeError, KeyError):
            raise ValueError("Syntax node source span missing") from None
        if type(start) is not int or type(end) is not int or start < 0 or end < start:
            raise ValueError("Invalid syntax node source span")
        if parent is None:
            depth = 0
            roots.append(node_id)
        else:
            if not isinstance(parent, str) or parent not in seen:
                raise ValueError("Syntax parent must precede child")
            parent_depth, a, b = seen[parent]
            if not a <= start <= end <= b:
                raise ValueError("Syntax child lies outside parent source span")
            depth = parent_depth + 1
            field = raw.get("field")
            field_index = raw.get("field_index")
            edge_label = field if isinstance(field, str) and field else "contains"
            if edge_label != "contains" and type(field_index) is int:
                edge_label = f"{edge_label}[{field_index}]"
            edges.append({"id": f"contains:{node_id}", "source": parent, "target": node_id,
                          "directed": True, "traceable": False, "kind": "structural_contains",
                          "label": edge_label, "presentation": {"stroke": "#748da8"}})
        seen[node_id] = depth, start, end
        fill, stroke = palette.get(kind, ("#f0f2f4", "#64748b"))
        nodes.append({"id": node_id, "label": label or kind, "kind": kind, "group": kind,
                      "position": {"x": 160 + depth * 300, "y": 70 + index * 80},
                      "presentation": {"fill": fill, "stroke": stroke,
                                       "tooltip": f"{kind}: {label} ({raw.get('status', 'structural')})"}})
    if roots != tree.get("root_ids"):
        raise ValueError("Syntax root inventory does not match parent links")
    return {"schema": "pah-shared.graph-view@1", "view_id": f"code-analyzer:syntax:{source_revision}",
            "source_revision": source_revision, "graph_role": GRAPH_ROLE,
            "title": f"{relative_path} — detailed syntax hierarchy (not execution flow)",
            "nodes": nodes, "edges": edges,
            "display": {"layout": "recorded", "coverage": {"scope": "exhaustive",
                        "total_nodes": len(nodes), "total_edges": len(edges)}}}
