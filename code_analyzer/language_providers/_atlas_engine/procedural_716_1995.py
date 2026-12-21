"""Main procedural containment (§7). Statement families are candidates."""
from .preamble_716_1995 import statement_head

_FAMILIES = {
    "data_processing": {"CALCULATE", "COMPARE"},
    "input_output": {"INPUT", "OUTPUT"},
    "control": {"LEAVE", "IF", "WHILE", "FOR", "GO", "PERFORM", "FINISH",
                "ENABLE", "DISABLE", "ESCAPE"},
    "signal": {"SETUP", "CONNECT", "DISCONNECT", "ARM", "FETCH", "CHANGE",
               "RESET", "APPLY", "REMOVE", "MEASURE", "INITIATE", "SENSE", "READ", "WRITE"},
    "timing": {"WAIT", "DO"},
    "databus": {"UPDATE"},
}


def group_main_procedures(nodes, parsed, positions, add):
    statements = {f"stmt-{i:06d}": s for i, s in enumerate(parsed.statements, 1)}
    original = list(nodes)
    by_parent = {}
    for n in original:
        by_parent.setdefault(n["parent_id"], []).append(n)
    before = {}
    for parent in original:
        if parent["kind"] not in ("program_structure", "procedure_body"):
            continue
        members = []
        started = False
        for child in by_parent.get(parent["id"], ()):
            if child["kind"] in ("program_boundary", "module_boundary"):
                continue
            if child["kind"] in ("program_preamble_structure", "local_preamble_structure"):
                continue
            stmt = statements.get(child.get("statement_id"))
            head = statement_head(stmt) if stmt else None
            family = next((k for k, verbs in _FAMILIES.items() if head and head.lexeme in verbs), None)
            if not started:
                if not family:
                    continue
                started = True
            if not stmt:
                continue
            members.append((child, family))
        if not members:
            continue
        span = positions.span(members[0][0]["span"]["start"]["offset"],
                              members[-1][0]["span"]["end"]["offset"])
        group = add(parent["id"] + "-main-procedural", parent["id"],
                    "main_procedural_structure", "Main procedural structure", span,
                    "body", "candidate_structure",
                    fields={"grammar_reference": "7.1", "recognition": "family_heads_only"})
        nodes.pop()
        before[members[0][0]["id"]] = group
        for child, family in members:
            child["parent_id"] = group["id"]
            if family:
                child["fields"]["procedural_family_candidate"] = family
    ordered = []
    for node in original:
        if node["id"] in before:
            ordered.append(before[node["id"]])
        ordered.append(node)
    nodes[:] = ordered
