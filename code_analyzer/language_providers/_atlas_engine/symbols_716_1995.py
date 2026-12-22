"""Partial declaration inventory for the source-anchored 1995 AST."""
from collections import defaultdict

_SCOPES = {"program_structure", "module_structure", "procedure_body"}
_NAMED = {"declared_label", "procedure_name", "signal_name", "complex_signal_name",
          "event_name", "event_interval_name", "event_indicator_name", "timer_name"}


def build_symbol_table(ast):
    nodes = ast["nodes"]
    by_id = {n["id"]: n for n in nodes}
    scopes = {"atlas95-root": {"id": "atlas95-root", "parent_scope": None, "kind": "source_unit"}}
    symbols = []
    diagnostics = []
    buckets = defaultdict(list)

    def enclosing(node):
        seen = set()
        parent = node.get("parent_id")
        while parent and parent not in seen:
            seen.add(parent)
            if parent in scopes:
                return parent
            current = by_id.get(parent)
            parent = current.get("parent_id") if current else None
        return "atlas95-root"

    # AST is source ordered, with containers before their children.
    for node in nodes:
        if node["kind"] in _SCOPES:
            scopes[node["id"]] = {"id": node["id"], "parent_scope": enclosing(node),
                                  "kind": node["kind"]}

    for node in nodes:
        if node["kind"] not in _NAMED:
            continue
        parent = by_id.get(node["parent_id"], {})
        kind = node["kind"]
        if kind == "procedure_name" and parent.get("kind") != "define_procedure_statement":
            continue
        # A declared label belongs to its binding; other names must be
        # directly attached to their defining statement.
        if kind != "declared_label" and not parent.get("kind", "").startswith("define_") and not parent.get("kind", "").startswith("identify_"):
            continue
        scope = enclosing(node)
        symbol = {"id": "symbol-" + node["id"], "name": node["name"], "kind": kind,
                  "scope_id": scope, "node_id": node["id"], "span": node["span"]}
        key = (scope, node["name"])
        if buckets[key]:
            diagnostics.append({"code": "duplicate_symbol_candidate", "severity": "warning",
                                "symbol_ids": [s["id"] for s in buckets[key]] + [symbol["id"]],
                                "span": node["span"],
                                "message": "Repeated declaration name in the same structural scope"})
        buckets[key].append(symbol)
        symbols.append(symbol)
    return {"schema": "code-analyzer.atlas.ieee716-1995.symbol-table@1",
            "status": "partial_structural_inventory", "scopes": list(scopes.values()),
            "symbols": symbols, "diagnostics": diagnostics,
            "reference_resolution_verified": False}
