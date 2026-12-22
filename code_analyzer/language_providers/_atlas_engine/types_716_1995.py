"""Partial declared-type inventory and literal array-bound checks."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation


def analyze_types(ast, symbols):
    children = defaultdict(list)
    for node in ast["nodes"]:
        children[node.get("parent_id")].append(node)
    by_id = {n["id"]: n for n in ast["nodes"]}
    declarations = []
    diagnostics = []

    def describe(node):
        parts = children.get(node["id"], ())
        result = {"kind": node["kind"], "node_id": node["id"]}
        if node["kind"] in ("base_type", "predeclared_type", "type_reference"):
            result["name"] = node["name"]
        result["parts"] = [describe(child) for child in parts]
        if node["kind"] == "array_dimension":
            bounds = [c for c in parts if c.get("field") in ("lower", "upper")]
            if len(bounds) == 2 and all(c["kind"] == "numeric_literal" for c in bounds):
                try:
                    low, high = (Decimal(c["name"]) for c in bounds)
                    if low.is_finite() and high.is_finite() and low > high:
                        diagnostics.append({"code": "reversed_array_bounds", "severity": "warning",
                                            "span": node["span"], "node_id": node["id"],
                                            "message": "Lower literal bound exceeds upper literal bound"})
                except InvalidOperation:
                    pass
        return result

    for symbol in symbols["symbols"]:
        label = by_id.get(symbol["node_id"], {})
        binding = by_id.get(label.get("parent_id"), {})
        if binding.get("kind") not in ("variable_binding", "type_binding"):
            continue
        type_nodes = [c for c in children[binding["id"]] if c.get("field") == "type"]
        if type_nodes:
            declarations.append({"symbol_id": symbol["id"], "type": describe(type_nodes[0])})
    return {"schema": "code-analyzer.atlas.ieee716-1995.type-analysis@1",
            "status": "partial_declared_types", "declarations": declarations,
            "diagnostics": diagnostics, "type_compatibility_verified": False,
            "dimension_semantics": "literal_bound_order_only"}
