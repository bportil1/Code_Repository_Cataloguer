"""Partial digital configuration syntax (§6.16)."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration


class DigitalParser(DeclarationParser):
    def parse_digital(self):
        action = self.take().text
        self.take(",")
        if action == "DEFINE":
            name = self.label("digital_name")
            self.take(",")
            attr = None
            if self.peek("GLOBAL") or self.peek("EXTERNAL"):
                attr = self.take().text
                self.take(",")
            self.take("DIGITAL")
            family = self.take().text
            children = [("name", name)]
            if family == "CONFIGURATION":
                kind = "define_digital_configuration_statement"
            elif family in ("SOURCE", "SENSOR"):
                kind = "define_digital_" + family.lower() + "_statement"
                self.take(",")
                if self.peek("SAME"):
                    d = self.i
                    self.take("SAME")
                    self.take("AS")
                    ref = self.label("digital_reference")
                    children.append(("same_as", self.node("digital_alias", "SAME AS", d, [("target", ref)])))
                else:
                    d = self.i
                    while self.peek() and not self.peek("$"):
                        self.take()
                    if self.i == d:
                        raise UnsupportedDeclaration("Missing digital specification")
                    children.append(("specification", self.node("digital_spec_candidate", "Specification", d)))
            else:
                raise UnsupportedDeclaration("Unsupported digital family")
        else:
            raise UnsupportedDeclaration("Unsupported digital action")
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected digital suffix")
        return self.node(kind, kind.replace("_", " ").upper(), 0, children,
                         action=action, attribute=attr)


def parse_digital(tokens):
    try:
        return DigitalParser(tokens).parse_digital()
    except UnsupportedDeclaration:
        return None


def group_digital(nodes, records, positions, add, diagnostics):
    """Group configuration members within their existing unit."""
    original = list(nodes)
    by_id = {n["id"]: n for n in original}
    active = None
    before = {}
    for node in original:
        kind = node["kind"]
        if kind in ("program_boundary", "module_boundary"):
            if active:
                diagnostics.append({"code": "unclosed_digital_configuration", "severity": "error",
                    "message": "Digital configuration lacks END before unit boundary (§6.16)",
                    "span": active["span"], "statement_id": active.get("statement_id")})
                active = None
            continue
        if kind == "define_digital_configuration_statement":
            if active:
                diagnostics.append({"code": "nested_digital_configuration", "severity": "error",
                    "message": "Nested digital configuration candidate (§6.16)",
                    "span": node["span"], "statement_id": node.get("statement_id")})
                continue
            active = add(node["id"] + "-configuration", node["parent_id"],
                         "digital_configuration_structure", "Digital configuration",
                         node["span"], "body", "partial_structure",
                         statement_id=node.get("statement_id"), fields={"closed": False,
                             "raw_name": node["fields"].get("raw_name")})
            nodes.pop()
            before[node["id"]] = active
            node["parent_id"] = active["id"]
        elif active and kind in ("define_digital_source_statement", "define_digital_sensor_statement"):
            node["parent_id"] = active["id"]
        elif (active and kind == "unparsed_statement"
              and records.get(node.get("statement_id"), {}).get("procedure_tree", {}).get("fields", {}).get("action") == "end"):
            tree = records[node["statement_id"]]["procedure_tree"]
            node["kind"] = "end_digital_configuration_statement"
            node["name"] = "END DIGITAL CONFIGURATION"
            node["fields"] = {"raw_name": tree["fields"]["raw_name"]}
            if tree["fields"]["raw_name"] != active["fields"].get("raw_name"):
                diagnostics.append({"code": "digital_configuration_name_mismatch", "severity": "error",
                    "message": "Configuration END label differs from DEFINE (§6.16.5)",
                    "span": node["span"], "statement_id": node.get("statement_id")})
            node["parent_id"] = active["id"]
            active["fields"]["closed"] = True
            active["span"] = active["navigation_span"] = positions.span(
                active["span"]["start"]["offset"], node["span"]["end"]["offset"])
            parent = by_id.get(active["parent_id"])
            if parent and parent["kind"] in ("program_preamble_structure", "module_preamble_structure"):
                end = max(parent["span"]["end"]["offset"], active["span"]["end"]["offset"])
                parent["span"] = parent["navigation_span"] = positions.span(parent["span"]["start"]["offset"], end)
            active = None
    if active:
        diagnostics.append({"code": "unclosed_digital_configuration", "severity": "error",
            "message": "Digital configuration lacks END (§6.16)",
            "span": active["span"], "statement_id": active.get("statement_id")})
    ordered = []
    for node in original:
        if node["id"] in before:
            ordered.append(before[node["id"]])
        ordered.append(node)
    nodes[:] = ordered
