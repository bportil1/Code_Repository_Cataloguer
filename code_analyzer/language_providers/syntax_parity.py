"""Provider-neutral syntax contract checks for analytical parity audits."""
from collections import Counter
from .contracts import SYNTAX_TREE_SCHEMA


def audit_syntax_tree(tree, *, source_length):
    """Check shared graph invariants without assuming equivalent languages."""
    errors = []
    if tree.get("schema") != SYNTAX_TREE_SCHEMA:
        errors.append({"code": "schema_mismatch"})
    nodes = tree.get("nodes", [])
    by_id = {}
    for n in nodes:
        ident = n.get("id")
        if not ident or ident in by_id:
            errors.append({"code": "missing_or_duplicate_id", "id": ident})
        by_id[ident] = n
        span = n.get("span") or {}
        start = span.get("start", {}).get("offset")
        end = span.get("end", {}).get("offset")
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start <= end <= source_length:
            errors.append({"code": "invalid_span", "id": ident})
    roots = {n.get("id") for n in nodes if n.get("parent_id") is None}
    if roots != set(tree.get("root_ids", [])):
        errors.append({"code": "root_mismatch"})
    done = set()
    for ident in by_id:
        path = set()
        current = ident
        while current is not None and current not in done:
            if current not in by_id:
                errors.append({"code": "missing_parent", "id": ident})
                break
            if current in path:
                errors.append({"code": "parent_cycle", "id": ident})
                break
            path.add(current)
            current = by_id[current].get("parent_id")
        done.update(path)
    roles = Counter(n.get("syntax_role", "unspecified") for n in nodes)
    return {"language": tree.get("language"), "valid_contract": not errors,
            "node_count": len(nodes), "role_counts": dict(roles), "errors": errors}


def compare_syntax_contracts(left, right, *, left_length, right_length):
    """Compare contract support and role counts; semantic parity needs fixtures."""
    a = audit_syntax_tree(left, source_length=left_length)
    b = audit_syntax_tree(right, source_length=right_length)
    roles = sorted(set(a["role_counts"]) | set(b["role_counts"]))
    return {"schema": "code-analyzer.syntax-parity-audit@1",
            "left": a, "right": b, "contracts_valid": a["valid_contract"] and b["valid_contract"],
            "role_counts": {r: [a["role_counts"].get(r, 0), b["role_counts"].get(r, 0)] for r in roles},
            "semantic_equivalence_verified": False}
