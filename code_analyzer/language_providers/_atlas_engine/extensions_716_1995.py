"""Partial extension and protocol statement envelopes (§§6.17–6.18)."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration


class ExtensionParser(DeclarationParser):
    def parse_extension(self):
        action = self.take().text
        self.take(",")
        attr = None
        children = []
        if self.peek("GLOBAL") or self.peek("EXTERNAL"):
            attr = self.take().text
            self.take(",")
        if action == "EXTEND":
            self.take("ATLAS")
            family = self.take().text
            if family not in ("NOUN", "MODIFIERS", "CONNECTIONS", "BUS-PARAMETER",
                              "PROTOCOL-PARAMETER", "BUS-MODE", "TEST-EQUIP-ROLE", "EXCHANGE-PIN"):
                raise UnsupportedDeclaration("Unsupported extension family")
            d = self.i - 1
            children.append(("family", self.node("extension_family", family, d)))
        elif action == "ESTABLISH":
            self.take("BUS")
            self.take("PROTOCOL")
            children.append(("name", self.label("protocol_name")))
            self.take(",")
            self.take("SPEC")
        else:
            raise UnsupportedDeclaration("Unsupported action")
        d = self.i
        while self.peek() and not self.peek("$"):
            self.take()
        if self.i == d:
            raise UnsupportedDeclaration("Missing extension or protocol fields")
        children.append(("definition", self.node("extension_field_candidate" if action == "EXTEND"
                                                else "protocol_field_candidate", "Definition fields", d)))
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected suffix")
        return self.node("extend_statement" if action == "EXTEND" else "establish_protocol_statement",
                         action, 0, children, attribute=attr, recognition="envelope_only")


def parse_extension(tokens):
    try:
        return ExtensionParser(tokens).parse_extension()
    except UnsupportedDeclaration:
        return None
