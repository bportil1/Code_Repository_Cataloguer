"""Cross-source candidate lookup over explicitly supplied analysis artifacts."""
from collections import defaultdict


def resolve_cross_file(sources):
    """Accept {source_id: details}; never open paths or discover other files.

    Only declarations marked GLOBAL or EXTERNAL are offered as candidates.
    Linkage compatibility and visibility are not established by this pass.
    """
    exports = defaultdict(list)
    for source_id, details in sorted(sources.items()):
        nodes = {n["id"]: n for n in details["standard_typed_ast"]["nodes"]}
        for symbol in details["standard_symbol_table"]["symbols"]:
            parent = nodes.get(symbol["node_id"], {}).get("parent_id")
            seen = set()
            attribute = None
            while parent in nodes and parent not in seen:
                seen.add(parent)
                node = nodes[parent]
                if node["kind"] == "declare_statement" or node["kind"].startswith("define_"):
                    attribute = node.get("fields", {}).get("attribute")
                    break
                parent = node.get("parent_id")
            if attribute in ("GLOBAL", "EXTERNAL"):
                exports[symbol["name"]].append({"source_id": source_id, "symbol_id": symbol["id"],
                                                "kind": symbol["kind"], "attribute": attribute})
    references = []
    for source_id, details in sorted(sources.items()):
        for ref in details["standard_scope_analysis"]["references"]:
            if ref["status"] != "unresolved":
                continue
            matches = [s for s in exports.get(ref["name"], ())
                       if s["source_id"] != source_id and s["kind"] == "declared_label"]
            references.append({"source_id": source_id, "node_id": ref["node_id"],
                               "name": ref["name"], "candidates": matches,
                               "status": "unique_candidate" if len(matches) == 1 else
                                         "ambiguous" if matches else "unresolved"})
    return {"schema": "code-analyzer.atlas.ieee716-1995.cross-file@1",
            "status": "explicit_sources_only", "references": references,
            "linkage_verified": False}
