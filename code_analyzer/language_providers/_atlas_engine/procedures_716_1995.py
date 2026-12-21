"""Partial procedure syntax and structural pairing (§§6.6, 14.26).

Only exact supported statement shapes are projected. Pairing is confined to
one program/module; name resolution, invocation and execution remain pending.
"""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration


class ProcedureParser(DeclarationParser):
    def parameter(self):
        start = self.i
        children = [("names", self.label("parameter_label"))]
        while self.peek(","):
            self.take(",")
            children.append(("names", self.label("parameter_label")))
        self.take("IS")
        children.append(("type", self.type_expression()))
        return self.node("procedure_parameter", "Parameter", start, children)

    def parameters(self):
        self.take("(")
        result = [("parameters", self.parameter())]
        while self.peek(","):
            self.take(",")
            result.append(("parameters", self.parameter()))
        self.take(")")
        return result

    def procedure(self):
        action = self.take().text
        if action not in ("DEFINE", "END", "LEAVE"):
            raise UnsupportedDeclaration("Unsupported procedure statement")
        self.take(",")
        name = self.label("procedure_name")
        children = [("name", name)]
        attribute = None
        timed = False
        if action == "DEFINE":
            self.take(",")
            if self.peek("GLOBAL") or self.peek("EXTERNAL"):
                d = self.i
                attribute = self.take().text
                children.append(("attribute", self.node("procedure_attribute", attribute, d)))
                self.take(",")
            if self.peek("TIMED"):
                d = self.i
                self.take("TIMED")
                self.take("DIGITAL")
                children.append(("modifier", self.node("procedure_modifier", "TIMED DIGITAL", d)))
                self.take(",")
                timed = True
            self.take("PROCEDURE")
            if self.peek("("):
                children.extend(self.parameters())
            if self.peek("RESULT"):
                d = self.i
                self.take("RESULT")
                params = self.parameters()
                children.append(("result", self.node("procedure_result", "RESULT", d, params)))
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected tokens after procedure statement")
        return self.node(action.lower() + "_procedure_statement", action + " PROCEDURE",
                         0, children, action=action.lower(), raw_name=name["name"],
                         attribute=attribute, timed_digital=timed)


def parse_procedure(tokens):
    try:
        return ProcedureParser(tokens).procedure(), None
    except UnsupportedDeclaration as exc:
        return None, str(exc)


def group_procedures(nodes, parsed, records, positions, add, diagnostics):
    """Pair procedure statements inside each unit and group local declarations."""
    from .preamble_716_1995 import statement_head

    statements = {f"stmt-{i:06d}": stmt for i, stmt in enumerate(parsed.statements, 1)}
    original = list(nodes)
    by_parent = {}
    for node in original:
        by_parent.setdefault(node["parent_id"], []).append(node)
    units = [n for n in original if n["kind"] in ("program_structure", "module_structure")]
    before = {}
    after = {}

    def create(node_id, parent, kind, name, span, field, status, **extra):
        node = add(node_id, parent, kind, name, span, field, status, **extra)
        nodes.pop()
        return node

    def issue(code, message, node, **details):
        diagnostics.append({"code": code, "message": message, "severity": "error",
                            "statement_id": node.get("statement_id"), "span": node["span"], **details})

    bodies = []
    for unit in units:
        stack = []
        unit_end = next((n["span"]["start"]["offset"] for n in by_parent.get(unit["id"], ())
                         if n["kind"] in ("program_boundary", "module_boundary")
                         and n["fields"].get("action") == "terminate"
                         and n["fields"].get("unit") == unit["fields"]["unit"]), unit["span"]["end"]["offset"])
        for node in by_parent.get(unit["id"], ()):
            if node["kind"] != "unparsed_statement":
                continue
            record = records.get(node.get("statement_id"), {})
            tree = record.get("procedure_tree")
            action = tree["fields"]["action"] if tree else None
            name = tree["fields"]["raw_name"] if tree else None
            if action == "define":
                if stack:
                    issue("nested_procedure_definition", "Procedure definition appears inside another procedure (§6.6.1)", node)
                parent = stack[-1]["body"]["id"] if stack else unit["id"]
                proc = create("atlas95-proc-" + node["statement_id"], parent,
                              "define_procedure_structure", name, node["span"], "body",
                              "partial_structure", statement_id=node["statement_id"],
                              fields={"raw_name": name, "attribute": tree["fields"]["attribute"],
                                      "timed_digital": tree["fields"]["timed_digital"], "closed": False})
                body = create(proc["id"] + "-body", proc["id"], "procedure_body", "Procedure body",
                              positions.span(node["span"]["end"]["offset"], node["span"]["end"]["offset"]),
                              "body", "partial_structure")
                if stack:
                    stack[-1]["members"].append(proc)
                before[node["id"]] = [proc]
                after[node["id"]] = [body]
                node["parent_id"] = proc["id"]
                node["kind"] = "define_procedure_statement"
                node["fields"]["project_procedure_tree"] = True
                stack.append({"proc": proc, "body": body, "name": name, "members": [],
                              "begin": node, "attribute": tree["fields"]["attribute"]})
                bodies.append(stack[-1])
                continue
            if not stack:
                if action == "leave":
                    issue("leave_outside_procedure", "LEAVE procedure has no enclosing definition (§6.6.4)", node)
                continue
            frame = stack[-1]
            if action == "end":
                node["parent_id"] = frame["proc"]["id"]
                node["kind"] = "end_procedure_statement"
                node["fields"]["project_procedure_tree"] = True
                if name != frame["name"]:
                    issue("procedure_name_mismatch", "DEFINE and END procedure labels differ (§6.6.5)", node,
                          expected_name=frame["name"], actual_name=name)
                frame["proc"]["fields"].update(closed=True, name_matches=name == frame["name"])
                end = node["span"]["end"]["offset"]
                begin = frame["begin"]["span"]["start"]["offset"]
                frame["proc"]["span"] = frame["proc"]["navigation_span"] = positions.span(begin, end)
                body_start = frame["begin"]["span"]["end"]["offset"]
                frame["body"]["span"] = frame["body"]["navigation_span"] = positions.span(body_start, node["span"]["start"]["offset"])
                if frame["attribute"] == "EXTERNAL" and frame["members"]:
                    issue("external_procedure_body", "EXTERNAL procedure must have an empty body (§6.6.3)", node)
                stack.pop()
                continue
            node["parent_id"] = frame["body"]["id"]
            from .preamble_716_1995 import statement_head
            stmt = statements.get(node.get("statement_id"))
            head = statement_head(stmt) if stmt else None
            if head:
                prefix = stmt.text[:head.span.start.offset - stmt.span.start.offset]
                header = prefix.rsplit("\n", 1)[-1].rsplit("\r", 1)[-1]
                if header.startswith("E"):
                    issue("entry_in_procedure", "Procedure bodies cannot contain entry points (§6.6.3)", node)
            frame["members"].append(node)
            if action == "leave":
                node["kind"] = "leave_procedure_statement"
                node["fields"]["project_procedure_tree"] = True
                if name != frame["name"]:
                    issue("leave_procedure_name_mismatch", "LEAVE label differs from enclosing procedure (§6.6.4)", node,
                          expected_name=frame["name"], actual_name=name)
        for frame in stack:
            issue("unclosed_procedure", "Procedure has no matching END before the unit ends", frame["begin"])
            end = unit_end
            frame["proc"]["span"] = frame["proc"]["navigation_span"] = positions.span(frame["begin"]["span"]["start"]["offset"], end)
            frame["body"]["span"] = frame["body"]["navigation_span"] = positions.span(frame["begin"]["span"]["end"]["offset"], end)
            frame["proc"]["fields"]["unclosed"] = True

    for frame in bodies:
        local = []
        in_preamble = True
        for node in frame["members"]:
            stmt = statements.get(node.get("statement_id"))
            head = statement_head(stmt) if stmt else None
            if not head or head.lexeme != "DECLARE":
                in_preamble = False
            if not in_preamble:
                if head and head.lexeme == "DECLARE":
                    issue("late_local_declaration", "Local DECLARE must immediately follow the procedure header (§6.2)", node)
                continue
            local.append(node)
            tree = records.get(node.get("statement_id"), {}).get("declaration_tree")
            if tree and tree["fields"]["attribute"] in ("GLOBAL", "EXTERNAL"):
                issue("local_declaration_attribute", "Local DECLARE cannot use GLOBAL or EXTERNAL (§6.2.4)", node)
        if not local:
            continue
        span = positions.span(local[0]["span"]["start"]["offset"], local[-1]["span"]["end"]["offset"])
        preamble = create(frame["proc"]["id"] + "-local", frame["body"]["id"], "local_preamble_structure",
                          "Local preamble", span, "preamble", "partial_structure",
                          fields={"grammar_reference": "6.2", "formal_lines": "75–76"})
        before.setdefault(local[0]["id"], []).append(preamble)
        for node in local:
            node["parent_id"] = preamble["id"]

    ordered = []
    for node in original:
        ordered.extend(before.get(node["id"], ()))
        ordered.append(node)
        ordered.extend(after.get(node["id"], ()))
    nodes[:] = ordered
