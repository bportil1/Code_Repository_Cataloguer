"""Shared viewer projections of retained 1995 relationship candidates."""
from hashlib import sha256


def semantic_graph_views(artifact, *, relative_path, source_revision):
    if not relative_path or not source_revision:
        raise ValueError("Semantic views require source identity")
    ast = {n["id"]: n for n in artifact["standard_typed_ast"]["nodes"]}
    layers = {name: [] for name in ("data", "calls", "signals", "resources", "timing", "databus")}
    for graph in artifact["standard_data_flow"]["graphs"]:
        for e in graph["def_use_edges"]:
            layers["data"].append((e["source"], e["target"], "definition_use", e.get("name", "")))
    for e in artifact["standard_call_graph"]["edges"]:
        layers["calls"].append((e["source"], e["target"], "call_candidate", e.get("call_node_id", "")))
    for e in artifact["standard_signal_dependencies"]["edges"]:
        layers["signals"].append((e["source"], e["target"], e["kind"], ""))
    for e in artifact["standard_resource_graph"]["edges"]:
        layers["resources"].append((e["source"], e["reference_node_id"], e["kind"], e["target"]))
    for e in artifact["standard_timing_event_graph"]["edges"]:
        layers["timing"].append((e["source"], e["target"], e["kind"], e.get("reference_node_id", "")))
    for e in artifact["standard_databus_graph"]["edges"]:
        layers["databus"].append((e["source"], e["reference_node_id"], e["kind"], e["target"]))
    views = {}
    for layer, links in layers.items():
        valid = [(a, b, kind, detail) for a, b, kind, detail in links if a in ast and b in ast]
        ids = {ident for a, b, _, _ in valid for ident in (a, b)}
        ordered = sorted(ids, key=lambda i: (ast[i]["span"]["start"]["offset"], i))
        nodes = [{"id": ident, "label": ast[ident]["name"] or ast[ident]["kind"],
                  "kind": ast[ident]["kind"], "group": ast[ident]["kind"],
                  "position": {"x": 170 + (i % 4) * 320, "y": 70 + (i // 4) * 100},
                  "presentation": {"fill": "#e9f6f2", "stroke": "#4e9b87"}}
                 for i, ident in enumerate(ordered)]
        edges = []
        for i, (a, b, kind, detail) in enumerate(valid):
            ident = sha256(repr((layer, i, a, b, kind, detail)).encode()).hexdigest()[:24]
            edges.append({"id": "semantic:" + ident, "source": a, "target": b, "kind": kind,
                          "label": kind.replace("_", " "), "directed": True, "traceable": False,
                          "presentation": {"stroke": "#9a6a12", "dashed": True}})
        views[layer] = {"schema": "pah-shared.graph-view@1",
                        "view_id": "atlas95:" + layer + ":" + source_revision,
                        "source_revision": source_revision, "graph_role": "code_analyzer.atlas95." + layer,
                        "title": relative_path + " — " + layer + " candidates",
                        "nodes": nodes, "edges": edges, "omitted_endpoint_count": len(links) - len(valid),
                        "display": {"layout": "recorded", "coverage": {"scope": "exhaustive",
                                     "total_nodes": len(nodes), "total_edges": len(edges)}}}
    return views
