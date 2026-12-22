"""Structural scope and reference candidates for the partial 1995 AST."""
from collections import defaultdict


def analyze_scopes(ast, table):
    nodes = {n["id"]: n for n in ast["nodes"]}
    scopes = {s["id"]: s for s in table["scopes"]}
    bindings = defaultdict(list)
    for symbol in table["symbols"]:
        bindings[(symbol["scope_id"], symbol["name"])].append(symbol["id"])

    def scope_chain(node):
        parent = node.get("parent_id")
        seen = set()
        result = []
        while parent and parent not in seen:
            seen.add(parent)
            if parent in scopes:
                result.append(parent)
            parent = nodes.get(parent, {}).get("parent_id")
        return result

    references = []
    for node in ast["nodes"]:
        if node.get("kind") != "data_reference_candidate":
            continue
        chain = scope_chain(node)
        matches = []
        for scope in chain:
            found = bindings.get((scope, node["name"]), ())
            if found:
                matches = list(found)
                break
        references.append({"node_id": node["id"], "name": node["name"],
                           "span": node["span"], "scope_chain": chain,
                           "candidate_symbol_ids": matches,
                           "status": "ambiguous_candidate" if len(matches) > 1 else
                                     "lexical_candidate" if matches else "unresolved"})
    return {"schema": "code-analyzer.atlas.ieee716-1995.scope-analysis@1",
            "status": "structural_candidates_only", "references": references,
            "lifetime_status": "unverified",
            "limitations": ["Visibility and namespace rules are not validated",
                            "GLOBAL and EXTERNAL linkage is unresolved",
                            "Runtime storage duration is not determined"]}
