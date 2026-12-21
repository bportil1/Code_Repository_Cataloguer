"""Partial complex signal statement envelopes (§6.21)."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration


class ComplexSignalParser(DeclarationParser):
    def parse_complex(self):
        action = self.take().text
        self.take(",")
        children = []
        attribute = None
        if action == "DEFINE":
            children.append(("name", self.label("complex_signal_name")))
            self.take(",")
            if self.peek("GLOBAL") or self.peek("EXTERNAL"):
                attribute = self.take().text
                self.take(",")
            self.take("COMPLEX")
            self.take("SIGNAL")
            kind = "define_complex_signal_statement"
        elif action == "SPECIFY":
            if self.peek("COMPLEX"):
                self.take("COMPLEX")
                family = self.take().text
                if family not in ("SIGNAL", "FUNCTION"):
                    raise UnsupportedDeclaration("Unsupported complex specification")
                kind = "specify_complex_" + family.lower() + "_statement"
                if family == "SIGNAL":
                    if self.peek() and self.parts[self.i].text.startswith("'"):
                        children.append(("signal", self.label("complex_signal_reference")))
                    else:
                        raise UnsupportedDeclaration("Unsupported signal reference")
            elif self.peek("AS"):
                self.take("AS")
                kind = "specify_component_signal_statement"
            else:
                self.take("SIGNAL")
                self.take("CONDITIONING")
                kind = "specify_signal_conditioning_statement"
            self.take(",")
        else:
            raise UnsupportedDeclaration("Unsupported complex signal action")
        while action == "SPECIFY" and self.peek() and not self.peek("$"):
            d = self.i
            depth = 0
            while self.peek():
                t = self.parts[self.i].text
                if depth == 0 and t in (",", "$"):
                    break
                depth += int(t == "(") - int(t == ")")
                if depth < 0:
                    raise UnsupportedDeclaration("Unbalanced field")
                self.take()
            if depth or self.i == d:
                raise UnsupportedDeclaration("Invalid field envelope")
            children.append(("fields", self.node("complex_field_candidate", "Specification field", d)))
            if not self.peek(","):
                break
            self.take(",")
        if action == "SPECIFY" and not children:
            raise UnsupportedDeclaration("Missing specification")
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected suffix")
        return self.node(kind, kind.replace("_", " ").upper(), 0, children, attribute=attribute)


def parse_complex(tokens):
    try:
        return ComplexSignalParser(tokens).parse_complex()
    except UnsupportedDeclaration:
        return None


def group_complex(nodes, records, positions, add, diagnostics):
    original = list(nodes)
    before = {}
    active = None
    def issue(code, message, node):
        diagnostics.append({"code": code, "message": message, "severity": "error",
                            "span": node["span"], "statement_id": node.get("statement_id")})
    for node in original:
        kind = node["kind"]
        if kind in ("program_boundary", "module_boundary"):
            if active:
                issue("unclosed_complex_signal", "Complex signal lacks END before unit boundary", active)
                active = None
            continue
        if kind == "define_complex_signal_statement":
            if active:
                issue("nested_complex_signal", "Nested complex signal definition", node)
                continue
            name = next((n["name"] for n in original if n["parent_id"] == node["id"]
                         and n["kind"] == "complex_signal_name"), None)
            group = add(node["id"] + "-complex", node["parent_id"], "complex_signal_structure",
                        "Complex signal", node["span"], "body", "partial_structure",
                        statement_id=node.get("statement_id"), fields={"raw_name": name, "closed": False})
            nodes.pop()
            before[node["id"]] = group
            node["parent_id"] = group["id"]
            active = group
        elif active and kind.startswith("specify_") and kind.endswith("_statement"):
            node["parent_id"] = active["id"]
        elif active and kind == "unparsed_statement":
            tree = records.get(node.get("statement_id"), {}).get("procedure_tree")
            if tree and tree["fields"].get("action") == "end":
                node["kind"] = "end_complex_signal_statement"
                node["name"] = "END COMPLEX SIGNAL"
                node["parent_id"] = active["id"]
                active["fields"]["closed"] = True
                if tree["fields"]["raw_name"] != active["fields"]["raw_name"]:
                    issue("complex_signal_name_mismatch", "END label differs from DEFINE", node)
                active["span"] = active["navigation_span"] = positions.span(
                    active["span"]["start"]["offset"], node["span"]["end"]["offset"])
                parent = next((n for n in original if n["id"] == active["parent_id"]), None)
                if parent and parent["kind"] in ("program_preamble_structure", "module_preamble_structure"):
                    parent["span"] = parent["navigation_span"] = positions.span(
                        parent["span"]["start"]["offset"], max(parent["span"]["end"]["offset"], active["span"]["end"]["offset"]))
                active = None
    if active:
        issue("unclosed_complex_signal", "Complex signal lacks END", active)
    ordered = []
    for node in original:
        if node["id"] in before:
            ordered.append(before[node["id"]])
        ordered.append(node)
    nodes[:] = ordered
