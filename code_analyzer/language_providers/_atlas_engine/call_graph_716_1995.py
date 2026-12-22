"""Partial static procedure-call graph for the 1995 typed AST."""
from collections import defaultdict


def build_call_graph(ast):
    nodes = {n["id"]: n for n in ast["nodes"]}
    children = defaultdict(list)
    for n in nodes.values():
        children[n.get("parent_id")].append(n)
    procedures = [n for n in nodes.values() if n["kind"] == "define_procedure_structure"]
    units = [n for n in nodes.values() if n["kind"] in ("program_structure", "module_structure")]

    def ancestor(node, kinds):
        parent = node.get("parent_id")
        seen = set()
        while parent in nodes and parent not in seen:
            seen.add(parent)
            n = nodes[parent]
            if n["kind"] in kinds:
                return n["id"]
            parent = n.get("parent_id")
        return None

    definitions = defaultdict(list)
    vertices = []
    for n in units + procedures:
        unit = n["id"] if n in units else ancestor(n, {"program_structure", "module_structure"})
        vertices.append({"id": n["id"], "name": n["name"], "kind": n["kind"], "span": n["span"]})
        if n["kind"] == "define_procedure_structure":
            name = n.get("fields", {}).get("raw_name")
            if name:
                definitions[(unit, name)].append(n["id"])

    calls = []
    edges = []
    for n in nodes.values():
        if n["kind"] != "perform_statement":
            continue
        ref = next((c for c in children[n["id"]] if c["kind"] == "procedure_reference"), None)
        unit = ancestor(n, {"program_structure", "module_structure"})
        caller = ancestor(n, {"define_procedure_structure"}) or unit
        name = ref["name"] if ref else None
        matches = definitions.get((unit, name), ()) if unit and name else ()
        status = "local_candidate" if len(matches) == 1 else "ambiguous" if matches else "unresolved"
        calls.append({"node_id": n["id"], "caller": caller, "name": name,
                      "span": n["span"], "candidate_targets": list(matches), "status": status})
        if caller and len(matches) == 1:
            edges.append({"source": caller, "target": matches[0], "call_node_id": n["id"]})
    return {"schema": "code-analyzer.atlas.ieee716-1995.call-graph@1",
            "status": "partial_local_candidates", "nodes": vertices, "calls": calls,
            "edges": edges, "linkage_verified": False}
