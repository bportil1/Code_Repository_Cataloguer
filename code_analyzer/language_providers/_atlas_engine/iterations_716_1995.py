"""Partial WHILE/THEN and FOR/THEN syntax (§§10.2–10.3)."""
from .expressions_716_1995 import ExpressionParser
from .declarations_716_1995 import UnsupportedDeclaration
from .tokens import TokenKind


def parse_iteration(tokens):
    try:
        p = ExpressionParser(tokens)
        action = p.take().text
        children = []
        if action == "WHILE":
            p.take(",")
            children.append(("condition", p.expression()))
            p.take(",")
            p.take("THEN")
            kind = "while_then_statement"
        elif action == "FOR":
            p.take(",")
            target = p.operand()
            if target["kind"] != "data_reference_candidate":
                return None
            children.append(("target", target))
            p.take("=")
            children.append(("first", p.expression()))
            p.take("THRU")
            children.append(("last", p.expression()))
            if (p.peek(",") and p.i + 1 < len(p.parts)
                    and p.parts[p.i + 1].text == "BY"):
                p.take(",")
                p.take("BY")
                children.append(("increment", p.expression()))
            p.take(",")
            p.take("THEN")
            kind = "for_then_statement"
        elif action in ("END", "LEAVE"):
            p.take(",")
            family = p.take().text
            if family not in ("WHILE", "FOR"):
                return None
            if action == "END" and p.peek(","):
                p.take(",")
                children.append(("message", p.label("message_literal")))
            elif action == "LEAVE" and p.peek("STEP"):
                p.take("STEP")
                d = p.i
                n = p.take()
                if n.kind != TokenKind.NUMBER or not n.text.isdecimal():
                    return None
                children.append(("step", p.node("step_number", n.text, d)))
            kind = action.lower() + "_" + family.lower() + "_statement"
        else:
            return None
        p.take("$")
        if p.peek():
            return None
        return p.node(kind, kind.replace("_", " ").upper(), 0, children)
    except UnsupportedDeclaration:
        return None


def group_control_structures(nodes, records, positions, add, diagnostics):
    """Group IF, WHILE and FOR together so mixed nesting preserves ownership."""
    original = list(nodes)
    by_parent = {}
    for node in original:
        by_parent.setdefault(node["parent_id"], []).append(node)
    before, after = {}, {}
    for parent in original:
        if parent["kind"] != "main_procedural_structure":
            continue
        stack = []

        def issue(code, message, node):
            diagnostics.append({"code": code, "message": message, "severity": "error",
                                "span": node["span"], "statement_id": node.get("statement_id")})

        def set_end(node, end):
            node["span"] = node["navigation_span"] = positions.span(
                node["span"]["start"]["offset"], end)

        for node in by_parent.get(parent["id"], ()):
            record = records.get(node.get("statement_id"), {})
            tree = record.get("conditional_tree") or record.get("iteration_tree")
            kind = tree["kind"] if tree else ""
            opens = {"if_then_statement": "if", "while_then_statement": "while",
                     "for_then_statement": "for"}
            if kind in opens:
                family = opens[kind]
                owner = stack[-1]["branch"]["id"] if stack else parent["id"]
                group_kind = "if_then_else_structure" if family == "if" else family + "_then_structure"
                group = add(node["id"] + "-" + family, owner, group_kind,
                            family.upper() + " THEN", node["span"], "body",
                            "partial_structure", fields={"closed": False})
                nodes.pop()
                before[node["id"]] = group
                node["parent_id"] = group["id"]
                end = node["span"]["end"]["offset"]
                branch = add(node["id"] + "-then", group["id"],
                             "then_segment" if family == "if" else "iteration_segment",
                             "THEN", positions.span(end, end), "then", "partial_structure")
                nodes.pop()
                after[node["id"]] = branch
                stack.append({"family": family, "group": group, "branch": branch, "else": False})
            elif kind == "else_statement" and stack and stack[-1]["family"] == "if":
                frame = stack[-1]
                if frame["else"]:
                    issue("duplicate_else", "IF structure contains more than one ELSE", node)
                    node["parent_id"] = frame["branch"]["id"]
                    continue
                set_end(frame["branch"], node["span"]["start"]["offset"])
                node["parent_id"] = frame["group"]["id"]
                end = node["span"]["end"]["offset"]
                branch = add(node["id"] + "-else", frame["group"]["id"], "else_segment",
                             "ELSE body", positions.span(end, end), "else", "partial_structure")
                nodes.pop()
                after[node["id"]] = branch
                frame.update(branch=branch, **{"else": True})
            elif kind in ("end_if_statement", "end_while_statement", "end_for_statement"):
                family = kind.split("_")[1]
                if stack and stack[-1]["family"] == family:
                    frame = stack.pop()
                    set_end(frame["branch"], node["span"]["start"]["offset"])
                    node["parent_id"] = frame["group"]["id"]
                    frame["group"]["fields"]["closed"] = True
                    set_end(frame["group"], node["span"]["end"]["offset"])
                else:
                    issue("unmatched_if_boundary" if family == "if" else "unmatched_iteration_boundary",
                          "Boundary does not match the innermost open structure", node)
                    if stack:
                        node["parent_id"] = stack[-1]["branch"]["id"]
            else:
                if kind == "else_statement":
                    issue("unmatched_if_boundary", "ELSE has no innermost open IF", node)
                if stack:
                    node["parent_id"] = stack[-1]["branch"]["id"]
        for frame in stack:
            family = frame["family"]
            diagnostics.append({"code": "unclosed_" + family, "severity": "error",
                                "message": family.upper() + " has no matching END in this procedural structure",
                                "span": frame["group"]["span"]})
            end = parent["span"]["end"]["offset"]
            set_end(frame["group"], end)
            set_end(frame["branch"], end)
    ordered = []
    for node in original:
        if node["id"] in before:
            ordered.append(before[node["id"]])
        ordered.append(node)
        if node["id"] in after:
            ordered.append(after[node["id"]])
    nodes[:] = ordered
