"""Reconcile observed partial syntax with the formal rule locator inventory."""
from collections import defaultdict
from .coverage_716_1995 import coverage_ledger


def reconcile_grammar(grammar):
    """Report observations without promoting candidate shapes to conformance."""
    ledger = coverage_ledger()
    rules = {r["rule"]: r for r in ledger["rows"]}
    observed = defaultdict(list)
    unmatched = []
    for statement in grammar.get("statements", ()):
        production = statement.get("production")
        if not production:
            continue
        evidence = {"statement_id": statement["statement_id"],
                    "status": statement.get("status", "unknown")}
        if production in rules:
            observed[production].append(evidence)
        else:
            unmatched.append({"production": production, **evidence})
    rows = []
    for name, rule in rules.items():
        evidence = observed.get(name, [])
        rows.append({"rule": name, "formal_line": rule["formal_line"],
                     "section": rule["section"],
                     "observation_status": "partial_observed" if evidence else "unobserved",
                     "observations": evidence,
                     "production_conformance_verified": False})
    return {"schema": "code-analyzer.atlas.ieee716-1995.reconciliation@1",
            "basis": "exact_production_name_and_current_source_observations",
            "rules": rows, "unmatched_observations": unmatched,
            "summary": {"total": len(rows), "partial_observed": len(observed),
                        "unobserved": len(rows) - len(observed), "verified": 0},
            "grammar_conformance_verified": False}
