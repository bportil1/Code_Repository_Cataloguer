"""Unified source-qualified representation of partial 1995 analysis artifacts."""
from urllib.parse import quote
from .cross_file_716_1995 import resolve_cross_file


def build_program_representation(sources):
    """Combine explicitly supplied artifacts without accessing the filesystem."""
    def qualify(source, local):
        return quote(source, safe="") + ":" + quote(local, safe="")

    nodes, edges, unresolved = {}, [], []
    cross = resolve_cross_file(sources)
    for source, artifact in sorted(sources.items()):
        for node in artifact["standard_typed_ast"]["nodes"]:
            ident = qualify(source, node["id"])
            nodes[ident] = {"id": ident, "source_id": source, "local_id": node["id"],
                            "kind": node["kind"], "name": node["name"], "span": node["span"]}
        for node in artifact["standard_typed_ast"]["nodes"]:
            parent = node.get("parent_id")
            if parent and qualify(source, parent) in nodes:
                edges.append({"source": qualify(source, parent),
                              "target": qualify(source, node["id"]), "kind": "contains"})
        for graph in artifact.get("standard_control_flow", {}).get("graphs", ()):
            for node in graph["nodes"]:
                ident = qualify(source, node["id"])
                if ident not in nodes:
                    nodes[ident] = {"id": ident, "source_id": source, "local_id": node["id"],
                                    "kind": node["kind"], "span": node.get("span")}
            for edge in graph["edges"]:
                a, b = qualify(source, edge["source"]), qualify(source, edge["target"])
                if a in nodes and b in nodes:
                    edges.append({"source": a, "target": b, "kind": "control:" + edge["kind"]})
    symbols = {(source, symbol["id"]): symbol["node_id"]
               for source, artifact in sources.items()
               for symbol in artifact["standard_symbol_table"]["symbols"]}
    for ref in cross["references"]:
        source = ref["source_id"]
        origin = qualify(source, ref["node_id"])
        if ref["status"] == "unique_candidate":
            candidate = ref["candidates"][0]
            dest = symbols.get((candidate["source_id"], candidate["symbol_id"]))
            target = qualify(candidate["source_id"], dest) if dest else None
            if origin in nodes and target in nodes:
                edges.append({"source": origin, "target": target, "kind": "cross_file_candidate"})
                continue
        unresolved.append(ref)
    return {"schema": "code-analyzer.atlas.ieee716-1995.program@1",
            "status": "partial_structural_candidates", "sources": sorted(sources),
            "nodes": list(nodes.values()), "edges": edges, "unresolved": unresolved,
            "semantic_linkage_verified": False}
