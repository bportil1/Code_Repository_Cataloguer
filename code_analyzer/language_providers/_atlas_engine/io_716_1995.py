"""Partial INPUT/OUTPUT syntax (§§9.1–9.2). No file access is performed."""
from .expressions_716_1995 import ExpressionParser
from .declarations_716_1995 import UnsupportedDeclaration


class IOParser(ExpressionParser):
    def file_access(self):
        action = self.take().text
        self.take(",")
        children = []
        if action == "DISABLE":
            children.append(("file", self.label("file_reference")))
        elif action == "ENABLE":
            d = self.i
            if self.peek("INPUT"):
                self.take("INPUT")
                self.take("FROM")
                mode = "INPUT FROM"
            else:
                if self.peek("OUTPUT"):
                    self.take("OUTPUT")
                    self.take("TO")
                    mode = "OUTPUT TO"
                else:
                    self.take("I-O")
                    mode = "I-O"
                if not (self.peek("OLD") or self.peek("NEW")):
                    raise UnsupportedDeclaration("Expected OLD or NEW")
                mode += " " + self.take().text
            value = self.expression()
            children.append(("mode", self.node("file_access_mode", mode, d, [("expression", value)])))
            self.take(",")
            self.take("VIA")
            children.append(("file", self.label("file_reference")))
        else:
            raise UnsupportedDeclaration("Unsupported access statement")
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected file access suffix")
        return self.node(action.lower() + "_file_access_statement", action, 0, children)

    def parse_io(self):
        action = self.take().text
        if action not in ("INPUT", "OUTPUT"):
            raise UnsupportedDeclaration("Unsupported I/O verb")
        self.take(",")
        children = []
        direction = "FROM" if action == "INPUT" else "TO"
        if self.peek(direction):
            d = self.i
            self.take(direction)
            file = self.label("file_reference")
            children.append(("file", self.node("file_direction", direction, d, [("file", file)])))
            self.take(",")
        if action == "INPUT":
            self.take("INTO")
            while True:
                target = self.operand()
                if target["kind"] != "data_reference_candidate":
                    raise UnsupportedDeclaration("Expected input target")
                children.append(("targets", target))
                if not self.peek(","):
                    break
                self.take(",")
        else:
            while True:
                d = self.i
                value = self.expression()
                parts = [("value", value)]
                if self.peek(":"):
                    self.take(":")
                    fmt = None
                    if self.peek() and self.parts[self.i].text in ("E-FORMAT", "OCTAL", "HEXADECIMAL", "BINARY"):
                        fmt = self.take().text
                    parts.append(("width", self.expression()))
                    if self.peek(":"):
                        self.take(":")
                        parts.append(("precision", self.expression()))
                    value = self.node("output_format", "Format", d, parts, format=fmt)
                children.append(("values", value))
                if not self.peek(","):
                    break
                self.take(",")
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected I/O suffix")
        return self.node(action.lower() + "_statement", action, 0, children,
                         recognition="partial_io_syntax")


def parse_io(tokens):
    try:
        return IOParser(tokens).parse_io()
    except UnsupportedDeclaration:
        return None


def parse_file_access(tokens):
    try:
        return IOParser(tokens).file_access()
    except UnsupportedDeclaration:
        return None
