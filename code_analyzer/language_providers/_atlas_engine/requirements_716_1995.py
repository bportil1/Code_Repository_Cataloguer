"""Partial INCLUDE and REQUIRE syntax (§§6.7–6.8). No module loading."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration
from .tokens import TokenKind


class RequirementParser(DeclarationParser):
    def word(self, *choices, kind):
        start = self.i
        p = self.take()
        if p.text not in choices:
            raise UnsupportedDeclaration("Unsupported " + kind)
        return self.node(kind, p.text, start)

    def parse_statement(self):
        action = self.take().text
        self.take(",")
        children = []
        if action == "INCLUDE":
            # NON-ATLAS is a hyphenated word, followed by MODULE.
            p = self.word("ATLAS", "NON-ATLAS", kind="module_kind")
            self.take("MODULE")
            p["span"]["end"] = vars(self.parts[self.i-1].span.end)
            p["name"] += " MODULE"
            children.append(("module_kind", p))
            children.append(("modules", self.label("module_name")))
            while self.peek(","):
                self.take(",")
                children.append(("modules", self.label("module_name")))
            self.take("$")
            if self.peek():
                raise UnsupportedDeclaration("Unexpected INCLUDE suffix")
            return self.node("include_statement", "INCLUDE", 0, children, action="include")
        if action != "REQUIRE":
            raise UnsupportedDeclaration("Unsupported statement")
        attribute = None
        if self.peek("GLOBAL") or self.peek("EXTERNAL"):
            attribute = self.take().text
            self.take(",")
        children.append(("requirements", self.label("requirement_name")))
        self.take(",")
        while self.peek() and self.parts[self.i].text.startswith("'"):
            children.append(("requirements", self.label("requirement_name")))
            self.take(",")
        d = self.i
        resource = self.take().text
        if resource == "DIGITAL":
            self.take("TIMER")
            resource = "DIGITAL TIMER"
        elif resource == "EVENT":
            self.take("MONITOR")
            resource = "EVENT MONITOR"
        elif resource not in ("SOURCE", "LOAD", "SENSOR", "TIMER"):
            raise UnsupportedDeclaration("Unsupported resource kind")
        children.append(("resource", self.node("resource_kind", resource, d)))
        if resource in ("SENSOR", "EVENT MONITOR"):
            self.take("(")
            while True:
                d = self.i
                p = self.take()
                if not p.text[0].isalpha():
                    raise UnsupportedDeclaration("Expected a characteristic mnemonic")
                children.append(("characteristics", self.node("characteristic_candidate", p.text, d)))
                if not self.peek(",") or resource == "EVENT MONITOR":
                    break
                self.take(",")
            self.take(")")
        # This subset accepts a simple noun only. Control, capability, limit
        # and connection fields need their own grammar and remain opaque.
        self.take(",")
        d = self.i
        words = []
        while self.peek() and not self.peek(",") and not self.peek("$"):
            noun = self.take()
            if noun.kind != TokenKind.IDENTIFIER:
                raise UnsupportedDeclaration("Expected a noun word")
            words.append(noun.text)
        if not words:
            raise UnsupportedDeclaration("Expected a noun")
        children.append(("noun", self.node("noun_candidate", " ".join(words), d)))
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unsupported REQUIRE fields")
        return self.node("require_statement", "REQUIRE", 0, children, action="require", attribute=attribute)


def parse_requirement(tokens):
    try:
        return RequirementParser(tokens).parse_statement()
    except UnsupportedDeclaration:
        return None
