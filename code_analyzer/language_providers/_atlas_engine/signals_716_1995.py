"""Partial DEFINE signal field projection (§6.5). Fields remain unresolved."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration
from .tokens import TokenKind


class SignalParser(DeclarationParser):
    def parse_signal(self):
        self.take("DEFINE")
        self.take(",")
        name = self.label("signal_name")
        self.take(",")
        self.take("SIGNAL")
        self.take(",")
        fields = [("name", name)]
        while True:
            start = self.i
            depth = 0
            while self.peek():
                t = self.parts[self.i]
                if depth == 0 and t.text in (",", "$"):
                    break
                if t.text == "(":
                    depth += 1
                elif t.text == ")":
                    depth -= 1
                    if depth < 0:
                        raise UnsupportedDeclaration("Unmatched parenthesis")
                self.take()
            if depth or self.i == start:
                raise UnsupportedDeclaration("Empty or unbalanced signal field")
            field = self.node("signal_field_candidate", "Signal field", start)
            placeholders = []
            j = start
            while j + 1 < self.i:
                if self.parts[j].text == "(" and self.parts[j+1].text == ")":
                    placeholders.append(("variables", {
                        "kind": "signal_placeholder", "name": "()",
                        "span": {"start": vars(self.parts[j].span.start),
                                 "end": vars(self.parts[j+1].span.end)},
                        "fields": {}, "children": []}))
                    j += 2
                else:
                    j += 1
            field["children"] = placeholders
            fields.append(("fields", field))
            if not self.peek(","):
                break
            self.take(",")
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected signal suffix")
        return self.node("define_signal_statement", "DEFINE SIGNAL", 0, fields,
                         raw_name=name["name"], recognition="field_envelopes_only")


def parse_signal(tokens):
    try:
        return SignalParser(tokens).parse_signal()
    except UnsupportedDeclaration:
        return None
