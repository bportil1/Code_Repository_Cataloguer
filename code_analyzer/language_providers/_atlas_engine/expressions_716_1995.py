"""Partial CALCULATE expression syntax (§8.1, Table 8-1)."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration
from .tokens import TokenKind

# Larger binding powers correspond to earlier evaluation in Table 8-1.
_POWER = {"EQ": 1, "NE": 1, "GT": 1, "LT": 1, "GE": 1, "LE": 1,
          "+": 2, "-": 2, "&": 2, "OR": 2,
          "*": 3, "/": 3, "DIV": 3, "MOD": 3, "AND": 3,
          "**": 4, "XOR": 4}
_FUNCTIONS = {"ABS", "SQRT", "INT", "ROUND", "LEN", "ORD", "SIZE", "COUNT",
              "SUCC", "PRED", "ODD", "DEC", "DIG"}


class ExpressionParser(DeclarationParser):
    def operator(self):
        if not self.peek():
            return None
        p = self.parts[self.i]
        if (p.text == "*" and self.i + 1 < len(self.parts)
                and self.parts[self.i+1].text == "*"
                and p.span.end.offset == self.parts[self.i+1].span.start.offset):
            return "**"
        return p.text if p.text in _POWER else None

    def operand(self):
        start = self.i
        if self.peek("+") or self.peek("-") or self.peek("NOT"):
            op = self.take().text
            value = self.operand()
            return self.node("unary_expression", op, start, [("operand", value)], operator=op)
        if self.peek("("):
            self.take("(")
            value = self.expression()
            self.take(")")
            return self.node("group_expression", "()", start, [("expression", value)])
        if self.peek() and self.parts[self.i].text in _FUNCTIONS:
            name = self.take().text
            children = []
            if self.peek("("):
                self.take("(")
                children.append(("arguments", self.expression()))
                while self.peek(","):
                    self.take(",")
                    children.append(("arguments", self.expression()))
                self.take(")")
            return self.node("function_candidate", name, start, children)
        if self.peek() and self.parts[self.i].text.startswith("'"):
            label = self.label("label_reference")
            children = [("base", label)]
            while self.peek("(") or self.peek("."):
                d = self.i
                if self.peek("("):
                    self.take("(")
                    indexes = [("indexes", self.expression())]
                    while self.peek(","):
                        self.take(",")
                        indexes.append(("indexes", self.expression()))
                    self.take(")")
                    children.append(("selectors", self.node("index_selector", "Index", d, indexes)))
                else:
                    self.take(".")
                    field = self.label("record_field_reference")
                    children.append(("selectors", self.node("field_selector", ".", d, [("field", field)])))
            return self.node("data_reference_candidate", label["name"], start, children)
        return self.constant()

    def expression(self, minimum=1):
        start = self.i
        left = self.operand()
        while True:
            op = self.operator()
            if op is None or _POWER[op] < minimum:
                break
            self.take()
            if op == "**":
                self.take("*")
            right = self.expression(_POWER[op] + 1)
            left = self.node("binary_expression", op, start, [("left", left), ("right", right)], operator=op)
        return left

    def calculate(self):
        self.take("CALCULATE")
        self.take(",")
        children = []
        while True:
            d = self.i
            if not self.peek() or not self.parts[self.i].text.startswith("'"):
                raise UnsupportedDeclaration("Expected a data reference")
            target = self.operand()
            if target["kind"] != "data_reference_candidate":
                raise UnsupportedDeclaration("Expected assignment target")
            self.take("=")
            value = self.expression()
            children.append(("assignments", self.node("assignment", "=", d,
                                                       [("target", target), ("value", value)])))
            if not self.peek(","):
                break
            self.take(",")
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected calculation suffix")
        return self.node("calculate_statement", "CALCULATE", 0, children)


def parse_calculation(tokens):
    try:
        return ExpressionParser(tokens).calculate()
    except UnsupportedDeclaration:
        return None
