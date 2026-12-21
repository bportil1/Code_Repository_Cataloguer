"""Partial source-anchored DECLARE grammar (§6.3, §18.6.3).

Recognizes a syntactic subset only. Names, type compatibility, scope and
initialization semantics require later passes. Unsupported input is preserved
by the caller as an opaque statement.
"""
from dataclasses import asdict, dataclass
import re

from .tokens import SourceSpan, TokenKind


@dataclass(frozen=True)
class Part:
    text: str
    kind: TokenKind
    span: SourceSpan


def _parts(tokens):
    """Join adjacent hyphenated words, preserving their original spans."""
    result = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        part = Part(t.lexeme, t.kind, t.span)
        i += 1
        while (part.kind == TokenKind.IDENTIFIER and i + 1 < len(tokens)
               and tokens[i].lexeme == "-"
               and tokens[i+1].kind == TokenKind.IDENTIFIER
               and part.span.end.offset == tokens[i].span.start.offset
               and tokens[i].span.end.offset == tokens[i+1].span.start.offset):
            part = Part(part.text + "-" + tokens[i+1].lexeme, part.kind,
                        SourceSpan(part.span.start, tokens[i+1].span.end))
            i += 2
        result.append(part)
    return result


class UnsupportedDeclaration(ValueError):
    pass


_PREDECLARED = {"BOOLEAN", "CHAR-CLASS", "DIG-CLASS"}
_ENUM_VALUES = {"FALSE", "TRUE", "BNR", "B1C", "B2C", "BSM", "BCD", "SBCD", "ASCII7", "ISO7"}
_BASE = {"LONG-DECIMAL", "DECIMAL", "INTEGER", "CHAR", "BIT"}


class DeclarationParser:
    def __init__(self, tokens):
        self.parts = _parts(tokens)
        self.i = 0

    def peek(self, text=None):
        if self.i >= len(self.parts):
            return False
        return self.parts[self.i].text == text if text is not None else True

    def take(self, text=None):
        if not self.peek(text):
            raise UnsupportedDeclaration("Expected " + (text or "a token"))
        part = self.parts[self.i]
        self.i += 1
        return part

    def node(self, kind, name, start, children=(), **fields):
        end = self.parts[self.i-1].span.end
        return {"kind": kind, "name": name,
                "span": asdict(SourceSpan(self.parts[start].span.start, end)),
                "fields": fields, "children": list(children)}

    def label(self, role):
        start = self.i
        p = self.take()
        if p.kind != TokenKind.STRING or len(p.text) < 3 or not p.text.startswith("'") or not p.text.endswith("'"):
            raise UnsupportedDeclaration("Expected an apostrophe-delimited label")
        return self.node(role, p.text, start, raw_literal=p.text)

    def constant(self):
        start = self.i
        if self.peek("+") or self.peek("-"):
            self.take()
            if not self.peek() or self.parts[self.i].kind != TokenKind.NUMBER:
                raise UnsupportedDeclaration("Expected a number after sign")
        p = self.take()
        if p.kind == TokenKind.NUMBER:
            if "'" in p.text:
                digits = re.fullmatch(r"([BOX])'([^']*)'", p.text)
                alphabet = {"B": "01", "O": "01234567", "X": "0123456789ABCDEF"}
                if (not digits or not digits[2]
                        or any(c not in alphabet[digits[1]] for c in digits[2])):
                    raise UnsupportedDeclaration("Invalid digital literal")
            kind = "numeric_literal"
        elif p.kind == TokenKind.STRING:
            if not p.text.endswith("'") or len(p.text) < 3:
                raise UnsupportedDeclaration("Incomplete string or label")
            kind = "character_literal" if p.text.startswith("C") else "constant_reference"
        elif p.text in _ENUM_VALUES:
            kind = "enumeration_value"
        else:
            raise UnsupportedDeclaration("Constant form is outside the supported subset")
        raw = "".join(x.text for x in self.parts[start:self.i])
        return self.node(kind, raw, start, raw_literal=raw)

    def subrange(self):
        start = self.i
        self.take("SUBRANGE")
        low = self.constant()
        self.take("THRU")
        high = self.constant()
        return self.node("subrange", "SUBRANGE", start, [("lower", low), ("upper", high)])

    def connection(self):
        start = self.i
        p = self.take()
        if p.kind != TokenKind.IDENTIFIER:
            raise UnsupportedDeclaration("Complex connection names are pending")
        return self.node("connection_name", p.text, start, raw_name=p.text)

    def type_expression(self):
        start = self.i
        p = self.take()
        word = p.text
        children = []
        if word in _BASE or word in _PREDECLARED:
            kind = "base_type" if word in _BASE else "predeclared_type"
            if word in _BASE and self.peek("SUBRANGE"):
                children.append(("subrange", self.subrange()))
            return self.node(kind, word, start, children)
        if p.kind == TokenKind.STRING and word.startswith("'") and word.endswith("'"):
            if self.peek("SUBRANGE"):
                children.append(("subrange", self.subrange()))
            return self.node("type_reference", word, start, children, raw_name=word)
        if word in ("ENUMERATION", "CONNECTION"):
            self.take("(")
            while True:
                item = self.label("enumeration_element") if word == "ENUMERATION" else self.connection()
                children.append(("elements", item))
                if not self.peek(","):
                    break
                self.take(",")
            self.take(")")
            if self.peek("SUBRANGE"):
                children.append(("subrange", self.subrange()))
            return self.node(word.lower() + "_type", word, start, children)
        if word == "ARRAY":
            self.take("(")
            while True:
                d = self.i
                low = self.constant()
                self.take("THRU")
                high = self.constant()
                children.append(("dimensions", self.node("array_dimension", "Dimension", d,
                                                         [("lower", low), ("upper", high)])))
                if not self.peek(","):
                    break
                self.take(",")
            self.take(")")
            self.take("OF")
            children.append(("element_type", self.type_expression()))
            return self.node("array_type", word, start, children)
        if word == "STRING":
            self.take("(")
            d = self.i
            size = self.take()
            if size.kind != TokenKind.NUMBER or not size.text.isdecimal():
                raise UnsupportedDeclaration("STRING length must be an unsigned integer")
            children.append(("length", self.node("numeric_literal", size.text, d, raw_literal=size.text)))
            self.take(")")
            self.take("OF")
            if not (self.peek("CHAR") or self.peek("BIT")):
                raise UnsupportedDeclaration("Expected CHAR or BIT")
            d = self.i
            base = self.take()
            children.append(("element_type", self.node("base_type", base.text, d)))
            if base.text == "CHAR" and self.peek("SUBRANGE"):
                children.append(("subrange", self.subrange()))
            return self.node("string_type", word, start, children)
        if word == "FILE":
            self.take("OF")
            if self.peek("UNTYPED") or self.peek("TEXT"):
                d = self.i
                item = self.take()
                children.append(("file_kind", self.node("file_kind", item.text, d)))
            else:
                children.append(("element_type", self.type_expression()))
            return self.node("file_type", word, start, children)
        if word == "RECORD":
            self.take("OF")
            self.take("[")
            while True:
                children.append(("fields", self.binding("record_field", False)))
                if not self.peek(";"):
                    break
                self.take(";")
            self.take("]")
            return self.node("record_type", word, start, children)
        raise UnsupportedDeclaration("Type form is outside the supported subset")

    def initializer(self):
        start = self.i
        children = []
        while True:
            d = self.i
            if self.peek("("):
                self.take("(")
                value = self.initializer()
                self.take(")")
                item = self.node("initializer_group", "Group", d, [("items", value)])
            else:
                value = self.constant()
                if self.peek("OF"):
                    self.take("OF")
                    if self.peek("("):
                        self.take("(")
                        repeated = self.initializer()
                        self.take(")")
                    else:
                        repeated = self.constant()
                    item = self.node("initializer_repeat", "OF", d,
                                     [("count", value), ("value", repeated)])
                else:
                    item = value
            children.append(("items", item))
            if not self.peek(","):
                break
            self.take(",")
        return self.node("initializer", "Initializer", start, children)

    def binding(self, kind, allow_initial):
        start = self.i
        children = [("names", self.label("declared_label"))]
        while self.peek(","):
            self.take(",")
            children.append(("names", self.label("declared_label")))
        self.take("IS")
        children.append(("type", self.type_expression()))
        if allow_initial and self.peek("INITIAL"):
            d = self.i
            self.take("INITIAL")
            self.take("=")
            value = self.initializer()
            children.append(("initial", self.node("initial_value", "INITIAL", d, [("value", value)])))
        return self.node(kind, "Binding", start, children)

    def parse(self):
        self.take("DECLARE")
        children = [("keyword", self.node("keyword", "DECLARE", 0))]
        self.take(",")
        attribute = None
        if self.peek("GLOBAL") or self.peek("EXTERNAL"):
            d = self.i
            attribute = self.take().text
            children.append(("attribute", self.node("declaration_attribute", attribute, d)))
            self.take(",")
        d = self.i
        form = self.take().text
        if form not in ("CONSTANT", "TYPE", "VARIABLE"):
            raise UnsupportedDeclaration("Unsupported DECLARE form")
        children.append(("form", self.node("declaration_form", form, d)))
        self.take(",")
        while True:
            if form == "VARIABLE":
                item = self.binding("variable_binding", True)
            else:
                d = self.i
                label = self.label("declared_label")
                self.take("IS")
                value = self.constant() if form == "CONSTANT" else self.type_expression()
                item = self.node(form.lower() + "_binding", form, d,
                                 [("name", label), ("value" if form == "CONSTANT" else "type", value)])
            children.append(("bindings", item))
            if not self.peek(";"):
                break
            self.take(";")
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected tokens after declaration")
        return self.node("declare_statement", "DECLARE " + form, 0, children,
                         form=form, attribute=attribute, reference="§6.3")


def parse_declaration(tokens):
    try:
        return DeclarationParser(tokens).parse(), None
    except UnsupportedDeclaration as exc:
        return None, str(exc)
