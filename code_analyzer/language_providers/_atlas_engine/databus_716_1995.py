"""Partial static §13 databus syntax. No bus access or protocol execution."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration


class DatabusParser(DeclarationParser):
    def field(self):
        start = self.i
        depth = 0
        while self.peek():
            t = self.parts[self.i].text
            if depth == 0 and t in (",", "$"):
                break
            depth += int(t == "(") - int(t == ")")
            if depth < 0:
                raise UnsupportedDeclaration("Unmatched parenthesis")
            self.take()
        if depth or self.i == start:
            raise UnsupportedDeclaration("Empty or unbalanced field")
        return self.node("databus_field_candidate", "Field", start)

    def parse_statement(self):
        action = self.take().text
        self.take(",")
        children = []
        if action == "DO":
            self.take("EXCHANGE")
            self.take("USING")
            children.append(("configuration", self.field()))
            kind = "do_exchange_statement_candidate"
        elif action in ("ENABLE", "DISABLE", "CONNECT", "DISCONNECT"):
            self.take("EXCHANGE-CONFIGURATION")
            children.append(("configuration", self.field()))
            kind = action.lower() + "_exchange_configuration_statement_candidate"
        elif action in ("UPDATE", "FETCH"):
            # Distinguish exchange forms from unrelated FETCH and UPDATE forms.
            if self.peek("EXCHANGE-CONFIGURATION"):
                return None
            start = self.i
            first = self.field()
            self.take(",")
            if not (self.peek("PROTOCOL") or self.peek("EXCHANGE")):
                return None
            family = self.take().text.lower()
            self.take("USING")
            children.append(("subject", first))
            children.append(("configuration", self.field()))
            kind = action.lower() + "_" + family + "_statement_candidate"
        else:
            return None
        while self.peek(","):
            self.take(",")
            children.append(("fields", self.field()))
        self.take("$")
        if self.peek():
            return None
        return self.node(kind, action + " EXCHANGE", 0, children,
                         recognition="field_envelopes_only")


def parse_databus(tokens):
    try:
        return DatabusParser(tokens).parse_statement()
    except UnsupportedDeclaration:
        return None
