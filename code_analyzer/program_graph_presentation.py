"""Project the partial 1995 program representation into the shared graph view."""
from hashlib import sha256
from .language_providers._atlas_engine.program_representation_716_1995 import build_program_representation


def program_graph_view(artifact, *, relative_path, source_revision):
    if not relative_path or not source_revision:
        raise ValueError("Program graph requires a source identity")
    program = build_program_representation({relative_path: artifact})
    nodes, edges, anchors = [], [], {}
    for index, n in enumerate(program["nodes"]):
        ident = n["id"]
        nodes.append({"id": ident, "label": n.get("name") or n["kind"],
                      "kind": n["kind"], "group": n["kind"],
                      "position": {"x": 170 + (index % 4) * 320, "y": 70 + (index // 4) * 100},
                      "presentation": {"fill": "#e9f4fc", "stroke": "#578bb0"}})
        anchors[ident] = {"local_id": n["local_id"], "span": n.get("span")}
    ids = set(anchors)
    for index, e in enumerate(program["edges"]):
        if e["source"] not in ids or e["target"] not in ids:
            raise ValueError("Program graph has an absent endpoint")
        edge_id = "program-edge-" + sha256(str(index).encode()).hexdigest()[:20]
        edges.append({"id": edge_id, **e, "label": e["kind"], "directed": True,
                      "traceable": False, "presentation": {"stroke": "#748da8",
                      "dashed": e["kind"] != "contains"}})
    return {"schema": "pah-shared.graph-view@1",
            "view_id": "code-analyzer:atlas95-program:" + source_revision,
            "source_revision": source_revision, "graph_role": "code_analyzer.atlas95_program",
            "title": relative_path + " — partial program graph",
            "nodes": nodes, "edges": edges, "source_anchors": anchors,
            "display": {"layout": "recorded", "coverage": {"scope": "exhaustive",
                         "total_nodes": len(nodes), "total_edges": len(edges)}},
            "semantic_linkage_verified": False}
