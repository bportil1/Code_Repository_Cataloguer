"""Shared graph-view projection of the partial ATLAS program overview."""


def overview_graph_view(overview, *, relative_path, source_revision):
    if not relative_path or not source_revision:
        raise ValueError("Overview requires a source identity")
    nodes, edges, anchors = [], [], {}
    depths = {}
    for i, n in enumerate(overview["nodes"]):
        ident, parent = n["id"], n["parent_id"]
        if ident in depths or (parent is not None and parent not in depths):
            raise ValueError("Invalid overview hierarchy")
        depth = depths[ident] = 0 if parent is None else depths[parent] + 1
        nodes.append({"id": ident, "label": n["name"], "kind": n["kind"],
                      "group": n["kind"], "position": {"x": 170 + depth * 320, "y": 70 + i * 90},
                      "presentation": {"fill": "#e9f4fc", "stroke": "#578bb0"}})
        anchors[ident] = {"span": n["span"], "direct_statement_kinds": n["direct_statement_kinds"]}
        if parent is not None:
            edges.append({"id": "overview:" + ident, "source": parent, "target": ident,
                          "kind": "contains", "label": "contains", "directed": True,
                          "traceable": False, "presentation": {"stroke": "#748da8"}})
    return {"schema": "pah-shared.graph-view@1", "view_id": "atlas95-overview:" + source_revision,
            "source_revision": source_revision, "graph_role": "code_analyzer.atlas95_overview",
            "title": relative_path + " — program overview", "nodes": nodes, "edges": edges,
            "source_anchors": anchors, "display": {"layout": "recorded",
            "coverage": {"scope": "exhaustive", "total_nodes": len(nodes), "total_edges": len(edges)}}}
