"""Static, partial §11.2 syntax projection. No signal execution or resolution."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration


class SingleActionParser(DeclarationParser):
    def fields_until_end(self):
        fields = []
        while self.peek() and not self.peek("$"):
            start = self.i
            depth = 0
            while self.peek():
                t = self.parts[self.i].text
                if depth == 0 and t in (",", "$"):
                    break
                depth += int(t == "(") - int(t == ")")
                if depth < 0:
                    raise UnsupportedDeclaration("Unbalanced field")
                self.take()
            if depth or self.i == start:
                raise UnsupportedDeclaration("Empty or unbalanced field")
            fields.append(self.node("single_action_field_candidate", "Field", start))
            if self.peek(","):
                self.take(",")
                if self.peek("$"):
                    raise UnsupportedDeclaration("Trailing separator")
            else:
                break
        return fields

    def parse_action(self):
        action = self.take().text
        self.take(",")
        children = []
        if action in ("ENABLE", "DISABLE"):
            if self.peek("EVENT"):
                self.take("EVENT")
                if action == "DISABLE" and self.peek("ALL"):
                    d = self.i
                    self.take("ALL")
                    children.append(("selection", self.node("all_events", "ALL", d)))
                else:
                    children.append(("events", self.label("event_reference")))
                    while self.peek(","):
                        self.take(",")
                        children.append(("events", self.label("event_reference")))
                kind = action.lower() + "_event_statement"
            elif self.peek("COMPLEX"):
                self.take("COMPLEX")
                self.take("SIGNAL")
                children.append(("signal", self.label("complex_signal_reference")))
                kind = action.lower() + "_complex_signal_statement"
            else:
                return None
        elif action in ("SETUP", "CONNECT", "DISCONNECT", "ARM", "FETCH", "CHANGE", "RESET"):
            # The detailed noun, characteristic and connection grammars remain
            # opaque. Retain balanced comma-delimited fields as candidates.
            fields = self.fields_until_end()
            if not fields:
                return None
            children.extend(("fields", field) for field in fields)
            kind = action.lower() + "_statement_candidate"
        else:
            return None
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected suffix")
        return self.node(kind, action, 0, children, recognition="partial_static_syntax")


def parse_single_action(tokens):
    try:
        return SingleActionParser(tokens).parse_action()
    except UnsupportedDeclaration:
        return None
