"""Partial IF/THEN/ELSE syntax and containment (§10.1)."""
from .expressions_716_1995 import ExpressionParser
from .declarations_716_1995 import UnsupportedDeclaration
from .tokens import TokenKind


def parse_conditional(tokens):
    try:
        p = ExpressionParser(tokens)
        action = p.take().text
        children = []
        if action == "IF":
            p.take(",")
            children.append(("condition", p.expression()))
            p.take(",")
            p.take("THEN")
            kind = "if_then_statement"
        elif action == "ELSE":
            kind = "else_statement"
        elif action == "END":
            p.take(",")
            p.take("IF")
            if p.peek(","):
                p.take(",")
                children.append(("message", p.label("message_literal")))
            kind = "end_if_statement"
        elif action == "LEAVE":
            p.take(",")
            p.take("IF")
            if p.peek("STEP"):
                p.take("STEP")
                d = p.i
                n = p.take()
                if n.kind != TokenKind.NUMBER or not n.text.isdecimal():
                    raise UnsupportedDeclaration("Expected step number")
                children.append(("step", p.node("step_number", n.text, d)))
            kind = "leave_if_statement"
        else:
            return None
        p.take("$")
        if p.peek():
            return None
        return p.node(kind, kind.replace("_", " ").upper(), 0, children)
    except UnsupportedDeclaration:
        return None


def group_conditionals(nodes, records, positions, add, diagnostics):
    original = list(nodes)
    by_parent = {}
    for n in original:
        by_parent.setdefault(n["parent_id"], []).append(n)
    before, after = {}, {}
    for parent in original:
        if parent["kind"] != "main_procedural_structure":
            continue
        stack = []
        for node in by_parent.get(parent["id"], ()):
            tree = records.get(node.get("statement_id"), {}).get("conditional_tree")
            kind = tree["kind"] if tree else None
            def issue(code, message):
                diagnostics.append({"code": code, "message": message, "severity": "error",
                                    "span": node["span"], "statement_id": node.get("statement_id")})
            if kind == "if_then_statement":
                owner = stack[-1]["branch"]["id"] if stack else parent["id"]
                group = add(node["id"] + "-if", owner, "if_then_else_structure", "IF THEN ELSE",
                            node["span"], "body", "partial_structure", fields={"closed": False})
                nodes.pop()
                before[node["id"]] = group
                node["parent_id"] = group["id"]
                branch = add(node["id"] + "-then", group["id"], "then_segment", "THEN",
                             positions.span(node["span"]["end"]["offset"], node["span"]["end"]["offset"]),
                             "then", "partial_structure")
                nodes.pop()
                after[node["id"]] = branch
                stack.append({"group": group, "branch": branch, "else": False})
            elif kind == "else_statement" and stack:
                frame = stack[-1]
                if frame["else"]:
                    issue("duplicate_else", "IF structure contains more than one ELSE")
                    node["parent_id"] = frame["branch"]["id"]
                    continue
                frame["branch"]["span"] = frame["branch"]["navigation_span"] = positions.span(
                    frame["branch"]["span"]["start"]["offset"], node["span"]["start"]["offset"])
                node["parent_id"] = frame["group"]["id"]
                branch = add(node["id"] + "-else", frame["group"]["id"], "else_segment", "ELSE body",
                             positions.span(node["span"]["end"]["offset"], node["span"]["end"]["offset"]),
                             "else", "partial_structure")
                nodes.pop()
                after[node["id"]] = branch
                frame.update(branch=branch, **{"else": True})
            elif kind == "end_if_statement" and stack:
                frame = stack.pop()
                frame["branch"]["span"] = frame["branch"]["navigation_span"] = positions.span(
                    frame["branch"]["span"]["start"]["offset"], node["span"]["start"]["offset"])
                node["parent_id"] = frame["group"]["id"]
                frame["group"]["fields"]["closed"] = True
                frame["group"]["span"] = frame["group"]["navigation_span"] = positions.span(
                    frame["group"]["span"]["start"]["offset"], node["span"]["end"]["offset"])
            else:
                if kind in ("else_statement", "end_if_statement") and not stack:
                    issue("unmatched_if_boundary", "Conditional boundary has no open IF")
                if stack:
                    node["parent_id"] = stack[-1]["branch"]["id"]
        for frame in stack:
            diagnostics.append({"code": "unclosed_if", "severity": "error",
                                "message": "IF has no END IF in this procedural structure",
                                "span": frame["group"]["span"]})
            end = parent["span"]["end"]["offset"]
            frame["group"]["span"] = frame["group"]["navigation_span"] = positions.span(
                frame["group"]["span"]["start"]["offset"], end)
            frame["branch"]["span"] = frame["branch"]["navigation_span"] = positions.span(
                frame["branch"]["span"]["start"]["offset"], end)
    ordered = []
    for node in original:
        if node["id"] in before:
            ordered.append(before[node["id"]])
        ordered.append(node)
        if node["id"] in after:
            ordered.append(after[node["id"]])
    nodes[:] = ordered
