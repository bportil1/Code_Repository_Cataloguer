"""Conservative expression-family inference for partial 1995 syntax."""
from collections import defaultdict


def validate_expressions(ast):
    children = defaultdict(list)
    for node in ast["nodes"]:
        children[node.get("parent_id")].append(node)
    inferred = {}
    diagnostics = []

    def infer(node):
        if node["id"] in inferred:
            return inferred[node["id"]]["family"]
        kind = node["kind"]
        family = "unknown"
        parts = {c.get("field"): c for c in children[node["id"]]}
        op = node.get("fields", {}).get("operator", node.get("name"))
        if kind == "numeric_literal":
            family = "digital" if "'" in node["name"] else "numeric"
        elif kind == "character_literal":
            family = "character"
        elif kind == "enumeration_value" and node["name"] in ("TRUE", "FALSE"):
            family = "boolean"
        elif kind == "group_expression" and "expression" in parts:
            family = infer(parts["expression"])
        elif kind in ("unary_expression", "binary_expression"):
            fields = ("operand",) if kind == "unary_expression" else ("left", "right")
            values = [infer(parts[f]) if f in parts else "unknown" for f in fields]
            if op in ("+", "-", "*", "/", "DIV", "MOD", "**") and all(v == "numeric" for v in values):
                family = "numeric"
            elif op in ("AND", "OR", "NOT") and all(v == "boolean" for v in values):
                family = "boolean"
            elif op in ("EQ", "NE", "GT", "LT", "GE", "LE") and len(values) == 2 and values[0] == values[1] != "unknown":
                family = "boolean"
            elif op == "&" and values == ["character", "character"]:
                family = "character"
            elif "unknown" not in values:
                diagnostics.append({"code": "expression_family_unresolved", "severity": "warning",
                                    "node_id": node["id"], "span": node["span"],
                                    "message": "Operand families require semantic review"})
        inferred[node["id"]] = {"node_id": node["id"], "family": family}
        return family

    kinds = {"numeric_literal", "character_literal", "enumeration_value", "group_expression",
             "unary_expression", "binary_expression", "data_reference_candidate", "function_candidate"}
    for node in ast["nodes"]:
        if node["kind"] in kinds:
            infer(node)
    return {"schema": "code-analyzer.atlas.ieee716-1995.expression-semantics@1",
            "status": "partial_family_inference", "expressions": list(inferred.values()),
            "diagnostics": diagnostics, "semantic_validation_verified": False}
