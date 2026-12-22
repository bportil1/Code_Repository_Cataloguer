"""Partial structural control-flow projection from the typed AST."""
from collections import defaultdict

_GROUPS = {"if_then_else_structure", "while_then_structure", "for_then_structure",
           "do_simultaneous_structure", "do_timed_digital_structure"}
_LOOPS = {"while_then_structure", "for_then_structure"}


def build_control_flow(ast, parsed):
    nodes = ast["nodes"]
    children = defaultdict(list)
    for n in nodes:
        children[n.get("parent_id")].append(n)
    numbers = {f"stmt-{i:06d}": s.numeric_prefix_candidate
               for i, s in enumerate(parsed.statements, 1)}
    graphs = []
    for main in (n for n in nodes if n["kind"] == "main_procedural_structure"):
        vertices, edges, unresolved = {}, [], []
        entry, exit_id = main["id"] + "-entry", main["id"] + "-exit"
        vertices[entry] = {"id": entry, "kind": "entry"}
        vertices[exit_id] = {"id": exit_id, "kind": "exit"}
        targets = defaultdict(list)
        jumps = []

        def vertex(n):
            vertices[n["id"]] = {"id": n["id"], "kind": n["kind"],
                                  "statement_id": n.get("statement_id"), "span": n["span"]}
            number = numbers.get(n.get("statement_id"))
            if number and len(number) == 6:
                targets[number].append(n["id"])
            return n["id"]

        def edge(a, b, kind="next"):
            if b is not None:
                edges.append({"source": a, "target": b, "kind": kind})

        def sequence(parent, continuation):
            items = [n for n in children[parent] if n["kind"] in _GROUPS or n.get("statement_id")]
            following = continuation
            for n in reversed(items):
                kind = n["kind"]
                if kind in _GROUPS:
                    members = children[n["id"]]
                    header = next((x for x in members if x.get("statement_id")), None)
                    if not header:
                        continue
                    h = vertex(header)
                    end = next((x for x in members if x["kind"].startswith("end_")
                                and x.get("statement_id")), None)
                    tail = vertex(end) if end else following
                    if end:
                        edge(tail, h if kind in _LOOPS else following,
                             "loop_back" if kind in _LOOPS else "next")
                    branches = [x for x in members if x["kind"] in
                                ("then_segment", "else_segment", "iteration_segment")]
                    if kind == "if_then_else_structure":
                        then = next((x for x in branches if x["kind"] == "then_segment"), None)
                        otherwise = next((x for x in branches if x["kind"] == "else_segment"), None)
                        edge(h, sequence(then["id"], tail) if then else tail, "true")
                        edge(h, sequence(otherwise["id"], tail) if otherwise else tail, "false")
                        for x in members:
                            if x["kind"] == "else_statement":
                                edge(vertex(x), tail)
                    elif kind in _LOOPS:
                        body = sequence(branches[0]["id"], tail) if branches else tail
                        edge(h, body, "iterate")
                        edge(h, following, "exit_loop")
                    else:
                        edge(h, tail, "concurrency_unmodeled")
                        unresolved.append({"node_id": h, "reason": "concurrency_order_unmodeled"})
                    following = h
                else:
                    v = vertex(n)
                    if kind == "finish_statement":
                        edge(v, exit_id, "finish")
                    elif kind == "go_to_statement":
                        step = next((x["name"] for x in children[v]
                                     if x["kind"] == "statement_number"), None)
                        jumps.append((v, step))
                    else:
                        edge(v, following)
                        if kind in ("unparsed_statement", "perform_statement",
                                    "leave_if_statement", "leave_for_statement", "leave_while_statement"):
                            unresolved.append({"node_id": v, "reason": "flow_semantics_unmodeled"})
                    following = v
            return following

        edge(entry, sequence(main["id"], exit_id))
        for v, step in jumps:
            matches = targets.get(step, [])
            if len(matches) == 1:
                edge(v, matches[0], "go_to")
            else:
                unresolved.append({"node_id": v, "reason": "ambiguous_or_missing_step", "step": step})
        graphs.append({"scope_id": main["id"], "entry": entry, "exit": exit_id,
                       "nodes": list(vertices.values()), "edges": edges,
                       "unresolved": unresolved})
    return {"schema": "code-analyzer.atlas.ieee716-1995.control-flow@1",
            "status": "partial_structural_candidates", "graphs": graphs,
            "execution_semantics_verified": False}
