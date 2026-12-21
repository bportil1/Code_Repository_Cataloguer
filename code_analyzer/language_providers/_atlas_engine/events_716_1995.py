"""Partial IDENTIFY event syntax (§§6.10–6.15)."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration
from .tokens import TokenKind


class EventParser(DeclarationParser):
    def identify(self):
        self.take("IDENTIFY")
        self.take(",")
        attribute = None
        if self.peek("GLOBAL") or self.peek("EXTERNAL"):
            attribute = self.take().text
            self.take(",")
        if self.peek("TIMER") or self.peek("DIGITAL"):
            digital = self.peek("DIGITAL")
            if digital:
                self.take("DIGITAL")
            self.take("TIMER")
            children = [("name", self.label("timer_name"))]
            self.take("TIME")
            self.take("INTERVAL")
            if self.peek("USING"):
                self.take("USING")
                children.append(("requirement", self.label("requirement_reference")))
            self.take(",")
            while True:
                d = self.i
                while self.peek() and not self.peek(",") and not self.peek("$"):
                    self.take()
                if self.i == d:
                    raise UnsupportedDeclaration("Empty timer characteristic")
                children.append(("characteristics", self.node("timer_characteristic_candidate", "Characteristic", d)))
                if not self.peek(","):
                    break
                self.take(",")
            self.take("$")
            if self.peek():
                raise UnsupportedDeclaration("Unexpected timer suffix")
            return self.node("identify_timer_statement", "IDENTIFY TIMER", 0, children,
                             attribute=attribute, digital=digital)
        if self.peek("EVENT"):
            self.take("EVENT")
            if self.peek("INTERVAL"):
                self.take("INTERVAL")
                family = "event_interval"
            elif self.peek("INDICATOR"):
                self.take("INDICATOR")
                family = "event_indicator"
            else:
                family = "event"
        else:
            raise UnsupportedDeclaration("Timer syntax remains pending")
        children = [("name", self.label(family + "_name"))]
        if family == "event_indicator":
            self.take("AS")
            self.take("SET")
            self.take("BY")
            children.append(("source_event", self.label("event_reference")))
        else:
            self.take("AS")
            if family == "event":
                if self.peek("MANUAL-INTERVENTION"):
                    d = self.i
                    self.take()
                    children.append(("definition", self.node("manual_intervention", "MANUAL-INTERVENTION", d)))
                elif self.peek("TIMER") or self.peek("DIGITAL"):
                    d = self.i
                    digital = self.peek("DIGITAL")
                    if digital:
                        self.take("DIGITAL")
                    self.take("TIMER")
                    refs = [("timer", self.label("timer_reference"))]
                    self.take("EQ")
                    j = self.i
                    number = self.take()
                    if number.kind != TokenKind.NUMBER:
                        raise UnsupportedDeclaration("Expected numeric time quantity")
                    unit = self.take()
                    if unit.kind != TokenKind.IDENTIFIER:
                        raise UnsupportedDeclaration("Expected time dimension")
                    refs.append(("time", self.node("time_quantity_candidate", number.text + unit.text, j)))
                    children.append(("definition", self.node("time_based_event", "Timer event", d, refs, digital=digital)))
                else:
                    d = self.i
                    every = self.peek("EVERY")
                    if every:
                        self.take()
                    count = self.take()
                    if count.kind != TokenKind.NUMBER or not count.text.isdecimal():
                        raise UnsupportedDeclaration("Unsupported event definition")
                    self.take("OCCURRENCES")
                    self.take("OF")
                    refs = [("event", self.label("event_reference"))]
                    if self.peek("AFTER"):
                        self.take()
                        j = self.i
                        n = self.take()
                        if n.kind != TokenKind.NUMBER or not n.text.isdecimal():
                            raise UnsupportedDeclaration("Expected occurrence count")
                        refs.append(("after_count", self.node("numeric_literal", n.text, j)))
                        self.take("OCCURRENCES")
                        self.take("OF")
                        refs.append(("after_event", self.label("event_reference")))
                    children.append(("definition", self.node("occurrences_of", "OCCURRENCES OF", d, refs,
                                                             count=count.text, every=every)))
            else:
                d = self.i
                if self.peek("FROM"):
                    self.take()
                    refs = [("from_event", self.label("event_reference"))]
                    self.take("TO")
                    refs.append(("to_event", self.label("event_reference")))
                    children.append(("definition", self.node("event_interval_range", "FROM TO", d, refs)))
                else:
                    refs = []
                    while True:
                        neg = self.peek("NOT")
                        if neg:
                            self.take()
                        j = self.i
                        ref = self.label("interval_reference")
                        if neg:
                            ref = self.node("negated_interval", "NOT", j-1, [("operand", ref)])
                        refs.append(("operands", ref))
                        if not any(self.peek(op) for op in ("AND", "OR", "XOR")):
                            break
                        j = self.i
                        op = self.take()
                        refs.append(("operators", self.node("interval_operator", op.text, j)))
                    children.append(("definition", self.node("event_interval_expression", "Interval expression", d, refs)))
        self.take("$")
        if self.peek():
            raise UnsupportedDeclaration("Unexpected IDENTIFY suffix")
        return self.node("identify_" + family + "_statement", "IDENTIFY " + family.replace("_", " ").upper(),
                         0, children, attribute=attribute, family=family)


def parse_event(tokens):
    try:
        return EventParser(tokens).identify()
    except UnsupportedDeclaration:
        return None
