"""Static §11.3 statement envelopes. Field semantics remain unresolved."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration

_ACTIONS = {"APPLY", "REMOVE", "MEASURE", "MONITOR", "VERIFY", "READ", "INITIATE"}
_PARENTHESIZED = {"MEASURE", "MONITOR", "VERIFY", "READ", "INITIATE"}


class MultipleActionParser(DeclarationParser):
    def field_list(self, stop):
        """Split only at the current nesting depth, retaining exact spans."""
        fields = []
        while self.peek() and not self.peek(stop):
            start = self.i
            depth = 0
            while self.peek():
                t = self.parts[self.i].text
                if depth == 0 and t in (",", stop):
                    break
                depth += int(t == "(") - int(t == ")")
                if depth < 0:
                    raise UnsupportedDeclaration("Unmatched closing parenthesis")
                self.take()
            if depth or self.i == start:
                raise UnsupportedDeclaration("Empty or unbalanced field")
            fields.append(self.node("multiple_action_field_candidate", "Field", start))
            if self.peek(","):
                self.take(",")
                if self.peek(stop):
                    raise UnsupportedDeclaration("Trailing separator")
            else:
                break
        return fields

    def parse_action(self):
        action = self.take().text
        if action not in _ACTIONS:
            return None
        self.take(",")
        children = []
        if action == "REMOVE" and self.peek("ALL"):
            d = self.i
            self.take("ALL")
            children.append(("selection", self.node("all_fields", "ALL", d)))
        else:
            if action in _PARENTHESIZED:
                d = self.i
                self.take("(")
                fields = self.field_list(")")
                if not fields or (action in {"MONITOR", "VERIFY"} and len(fields) != 1):
                    return None
                self.take(")")
                children.append(("header", self.node("measured_fields_candidate", "Header", d,
                                 [("fields", f) for f in fields])))
                self.take(",")
            fields = self.field_list("$")
            if not fields:
                return None
            children.extend(("fields", f) for f in fields)
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected suffix")
        return self.node(action.lower() + "_statement_candidate", action, 0, children,
                         recognition="field_envelopes_only")


def parse_multiple_action(tokens):
    try:
        return MultipleActionParser(tokens).parse_action()
    except UnsupportedDeclaration:
        return None
