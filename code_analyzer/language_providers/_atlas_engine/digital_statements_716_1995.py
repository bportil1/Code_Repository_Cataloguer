"""Partial static §11.4 syntax projection. No digital operation is executed."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration


class DigitalStatementParser(DeclarationParser):
    def field_until(self, stop_at_on=False):
        start = self.i
        depth = 0
        while self.peek():
            t = self.parts[self.i].text
            if depth == 0 and (t in (",", "$") or (stop_at_on and t == "ON")):
                break
            depth += int(t == "(") - int(t == ")")
            if depth < 0:
                raise UnsupportedDeclaration("Unmatched closing parenthesis")
            self.take()
        if depth or self.i == start:
            raise UnsupportedDeclaration("Empty or unbalanced field")
        return self.node("digital_field_candidate", "Field", start)

    def parse_statement(self):
        action = self.take().text
        if action not in ("STIMULATE", "SENSE", "PROVE"):
            return None
        self.take(",")
        children = []
        if self.peek("WHEN"):
            children.append(("when", self.field_until()))
            self.take(",")
        if action != "STIMULATE" and self.peek("SENSE-WINDOW"):
            children.append(("window", self.field_until()))
            self.take(",")
        body = []
        while self.peek() and not self.peek("ON") and not self.peek("$"):
            body.append(("fields", self.field_until(stop_at_on=True)))
            if self.peek(","):
                self.take(",")
                if self.peek("$"):
                    raise UnsupportedDeclaration("Missing ON field")
            else:
                raise UnsupportedDeclaration("Expected separator before ON field")
        if not body:
            return None
        children.extend(body)
        self.take("ON")
        d = self.i - 1
        target = self.field_until()
        children.append(("on", self.node("on_field_candidate", "ON", d, [("field", target)])))
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected suffix")
        return self.node(action.lower() + "_statement_candidate", action, 0, children,
                         recognition="field_envelopes_only")


def parse_digital_statement(tokens):
    try:
        return DigitalStatementParser(tokens).parse_statement()
    except UnsupportedDeclaration:
        return None
