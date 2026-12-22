"""Hierarchical overview of recognized 1995 program structures."""
from collections import Counter, defaultdict

_LEVELS = {"source_unit", "program_structure", "module_structure",
           "define_procedure_structure", "program_preamble_structure",
           "module_preamble_structure", "local_preamble_structure",
           "main_procedural_structure", "if_then_else_structure",
           "while_then_structure", "for_then_structure",
           "do_simultaneous_structure", "do_timed_digital_structure",
           "then_segment", "else_segment", "iteration_segment"}


def build_overview(ast):
    """Keep structural containers and summarize their direct contents."""
    nodes = {n["id"]: n for n in ast["nodes"]}
    records, nearest = {}, {}
    for node in ast["nodes"]:
        parent = node.get("parent_id")
        if node["kind"] in _LEVELS:
            records[node["id"]] = {
                "id": node["id"], "parent_id": nearest.get(parent),
                "kind": node["kind"], "name": node["name"], "span": node["span"],
                "direct_statement_kinds": Counter(), "children": []}
            if nearest.get(parent) in records:
                records[nearest[parent]]["children"].append(node["id"])
            nearest[node["id"]] = node["id"]
        else:
            nearest[node["id"]] = nearest.get(parent)
            owner = nearest.get(parent)
            if owner in records and node.get("syntax_role") == "statement":
                records[owner]["direct_statement_kinds"][node["kind"]] += 1
    for record in records.values():
        record["direct_statement_kinds"] = dict(sorted(record["direct_statement_kinds"].items()))
    return {"schema": "code-analyzer.atlas.ieee716-1995.overview@1",
            "status": "partial_structural_overview",
            "roots": [r["id"] for r in records.values() if r["parent_id"] is None],
            "nodes": list(records.values()), "semantic_completeness_verified": False}
