"""Partial reaching-definitions analysis over structural control-flow graphs."""
from collections import defaultdict, deque


def build_data_flow(ast, control_flow):
    nodes = {n["id"]: n for n in ast["nodes"]}
    children = defaultdict(list)
    for n in nodes.values():
        children[n.get("parent_id")].append(n)

    def descendants(root):
        todo = list(children[root])
        seen = set()
        while todo:
            n = todo.pop()
            if n["id"] in seen:
                continue
            seen.add(n["id"])
            yield n
            todo.extend(children[n["id"]])

    results = []
    for graph in control_flow["graphs"]:
        ids = {n["id"] for n in graph["nodes"]}
        predecessors, successors = defaultdict(set), defaultdict(set)
        for e in graph["edges"]:
            predecessors[e["target"]].add(e["source"])
            successors[e["source"]].add(e["target"])
        definitions, uses = {}, defaultdict(set)
        for vertex in ids:
            for n in descendants(vertex):
                if n["kind"] != "data_reference_candidate":
                    continue
                parent = nodes.get(n.get("parent_id"), {})
                if parent.get("kind") == "assignment" and n.get("field") == "target":
                    definitions.setdefault(vertex, set()).add(n["name"])
                else:
                    uses[vertex].add(n["name"])

        incoming = {v: set() for v in ids}
        outgoing = {v: set() for v in ids}
        queue = deque(ids)
        queued = set(ids)
        while queue:
            v = queue.popleft()
            queued.discard(v)
            merged = set().union(*(outgoing[p] for p in predecessors[v]))
            killed = definitions.get(v, set())
            out = {(name, origin) for name, origin in merged if name not in killed}
            out.update((name, v) for name in killed)
            incoming[v] = merged
            if out != outgoing[v]:
                outgoing[v] = out
                for successor in successors[v]:
                    if successor not in queued:
                        queue.append(successor)
                        queued.add(successor)

        edges, unresolved = [], []
        for v, names in sorted(uses.items()):
            for name in sorted(names):
                origins = sorted(origin for symbol, origin in incoming[v] if symbol == name)
                if not origins:
                    unresolved.append({"node_id": v, "name": name})
                for origin in origins:
                    edges.append({"source": origin, "target": v, "name": name})
        results.append({"scope_id": graph["scope_id"], "def_use_edges": edges,
                        "unresolved_uses": unresolved,
                        "definitions": [{"node_id": v, "names": sorted(names)}
                                        for v, names in sorted(definitions.items())]})
    return {"schema": "code-analyzer.atlas.ieee716-1995.data-flow@1",
            "status": "partial_structural_candidates", "graphs": results,
            "limitations": ["Only explicit assignment targets are definitions",
                            "Names are matched without alias or scope resolution",
                            "Statement-internal ordering and call effects are unmodeled"],
            "execution_semantics_verified": False}
