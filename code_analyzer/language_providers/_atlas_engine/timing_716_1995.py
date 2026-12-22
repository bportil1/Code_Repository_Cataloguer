"""Partial static timing syntax (§12); no clocks or concurrent tasks are run."""
from .declarations_716_1995 import DeclarationParser, UnsupportedDeclaration


class TimingParser(DeclarationParser):
    def remainder(self, kind):
        start = self.i
        depth = 0
        while self.peek() and not self.peek("$"):
            t = self.take().text
            depth += int(t == "(") - int(t == ")")
            if depth < 0:
                raise UnsupportedDeclaration("Unbalanced field")
        if depth or self.i == start:
            raise UnsupportedDeclaration("Empty or unbalanced field")
        return self.node(kind, "Field", start)

    def timing(self):
        action = self.take().text
        children = []
        if action == "READ":
            self.take(",")
            self.take("(")
            self.take("TIME")
            self.take("INTO")
            children.append(("target", self.label("data_store_candidate")))
            self.take(")")
            self.take(",")
            self.take("TIMER")
            children.append(("timer", self.label("timer_reference")))
            kind = "read_timer_statement"
        elif action == "RESET":
            self.take(",")
            digital = self.peek("DIGITAL")
            if digital:
                self.take("DIGITAL")
            self.take("TIMER")
            if self.peek("ALL"):
                d = self.i
                self.take("ALL")
                children.append(("selection", self.node("all_timers", "ALL", d)))
            else:
                children.append(("timers", self.label("timer_reference")))
                while self.peek(","):
                    self.take(",")
                    children.append(("timers", self.label("timer_reference")))
            kind = "reset_timer_statement"
        elif action == "WAIT":
            self.take("FOR")
            self.take(",")
            children.append(("field", self.remainder("wait_field_candidate")))
            kind = "wait_for_statement"
        elif action == "DO":
            self.take(",")
            if self.peek("SIMULTANEOUS"):
                self.take("SIMULTANEOUS")
                kind = "do_simultaneous_statement"
            else:
                self.take("TIMED")
                self.take("DIGITAL")
                kind = "do_timed_digital_statement"
            if self.peek(","):
                self.take(",")
                children.append(("fields", self.remainder("do_field_candidate")))
            elif kind == "do_timed_digital_statement":
                return None
        elif action == "END":
            self.take(",")
            self.take("DO")
            kind = "end_do_statement"
        else:
            return None
        self.take("$")
        if self.peek():
            return None
        return self.node(kind, kind.replace("_", " ").upper(), 0, children)


def parse_timing(tokens):
    try:
        return TimingParser(tokens).timing()
    except UnsupportedDeclaration:
        return None


def group_timing(nodes, records, positions, add, diagnostics):
    original = list(nodes)
    by_parent = {}
    for node in original:
        by_parent.setdefault(node["parent_id"], []).append(node)
    before = {}
    for parent in original:
        if parent["kind"] not in ("main_procedural_structure", "then_segment",
                                   "else_segment", "iteration_segment"):
            continue
        stack = []
        for node in by_parent.get(parent["id"], ()):
            tree = records.get(node.get("statement_id"), {}).get("timing_tree")
            kind = tree["kind"] if tree else ""
            if kind in ("do_simultaneous_statement", "do_timed_digital_statement"):
                owner = stack[-1][1]["id"] if stack else parent["id"]
                family = kind.removesuffix("_statement")
                group = add(node["id"] + "-structure", owner, family + "_structure",
                            family.replace("_", " ").upper(), node["span"], "body",
                            "partial_structure", fields={"closed": False})
                nodes.pop()
                before[node["id"]] = group
                node["parent_id"] = group["id"]
                stack.append((group, group))
            elif kind == "end_do_statement":
                if stack:
                    group, _ = stack.pop()
                    node["parent_id"] = group["id"]
                    group["fields"]["closed"] = True
                    group["span"] = group["navigation_span"] = positions.span(
                        group["span"]["start"]["offset"], node["span"]["end"]["offset"])
                else:
                    diagnostics.append({"code": "unmatched_end_do", "severity": "error",
                                        "message": "END DO has no open DO in this segment",
                                        "span": node["span"]})
                    if stack:
                        node["parent_id"] = stack[-1][1]["id"]
            elif stack:
                node["parent_id"] = stack[-1][1]["id"]
        for group, _ in stack:
            diagnostics.append({"code": "unclosed_do", "severity": "error",
                                "message": "DO has no END DO in this segment", "span": group["span"]})
            group["span"] = group["navigation_span"] = positions.span(
                group["span"]["start"]["offset"], parent["span"]["end"]["offset"])
    ordered = []
    for node in original:
        if node["id"] in before:
            ordered.append(before[node["id"]])
        ordered.append(node)
    nodes[:] = ordered
