"""Partial GO TO, PERFORM and FINISH syntax (§§10.4–10.6)."""
from .expressions_716_1995 import ExpressionParser
from .declarations_716_1995 import UnsupportedDeclaration
from .tokens import TokenKind


class TransferParser(ExpressionParser):
    def parenthesized(self, targets=False):
        self.take("(")
        values = []
        while True:
            value = self.operand() if targets else self.expression()
            if targets and value["kind"] != "data_reference_candidate":
                raise UnsupportedDeclaration("Expected result data store")
            values.append(("targets" if targets else "arguments", value))
            if not self.peek(","):
                break
            self.take(",")
        self.take(")")
        return values

    def transfer(self):
        action = self.take().text
        children = []
        timed = False
        if action == "GO":
            self.take("TO")
            self.take(",")
            self.take("STEP")
            d = self.i
            n = self.take()
            if n.kind != TokenKind.NUMBER or len(n.text) != 6 or not n.text.isdecimal():
                raise UnsupportedDeclaration("Expected six-digit statement number")
            children.append(("step", self.node("statement_number", n.text, d, raw_number=n.text)))
            kind = "go_to_statement"
        elif action == "PERFORM":
            self.take(",")
            if self.peek("TIMED"):
                d = self.i
                self.take("TIMED")
                self.take("DIGITAL")
                children.append(("modifier", self.node("procedure_modifier", "TIMED DIGITAL", d)))
                timed = True
            children.append(("procedure", self.label("procedure_reference")))
            if self.peek("("):
                children.extend(self.parenthesized())
            if self.peek("RESULT"):
                d = self.i
                self.take("RESULT")
                targets = self.parenthesized(targets=True)
                children.append(("result", self.node("procedure_result", "RESULT", d, targets)))
            kind = "perform_statement"
        elif action == "FINISH":
            kind = "finish_statement"
        else:
            raise UnsupportedDeclaration("Unsupported transfer")
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected transfer suffix")
        return self.node(kind, kind.replace("_", " ").upper(), 0, children, timed_digital=timed)


def parse_transfer(tokens):
    try:
        return TransferParser(tokens).transfer()
    except UnsupportedDeclaration:
        return None
