"""Static named-reference relationships in the partial 1995 AST."""
from collections import defaultdict

_DEFINITIONS = {"signal_name", "complex_signal_name", "event_name",
                "event_interval_name", "event_indicator_name", "timer_name"}
_REFERENCES = {"signal_reference": "signal_name",
               "complex_signal_reference": "complex_signal_name",
               "event_reference": "event_name",
               "timer_reference": "timer_name"}
_UNITS = {"program_structure", "module_structure"}


def build_signal_dependencies(ast):
    nodes = {n["id"]: n for n in ast["nodes"]}

    def unit_of(node):
        parent = node.get("parent_id")
        seen = set()
        while parent in nodes and parent not in seen:
            seen.add(parent)
            current = nodes[parent]
            if current["kind"] in _UNITS:
                return parent
            parent = current.get("parent_id")
        return None

    definitions = defaultdict(list)
    vertices, edges, references = [], [], []
    for n in nodes.values():
        if n["kind"] in _DEFINITIONS:
            parent = nodes.get(n.get("parent_id"), {})
            if not parent.get("kind", "").startswith(("define_", "identify_")):
                continue
            unit = unit_of(n)
            if unit is not None:
                definitions[(unit, n["kind"], n["name"])].append(n["id"])
                vertices.append({"id": n["id"], "name": n["name"], "kind": n["kind"],
                                 "unit_id": unit, "span": n["span"]})
    for n in nodes.values():
        if n["kind"] not in _REFERENCES:
            continue
        unit = unit_of(n)
        matches = definitions.get((unit, _REFERENCES[n["kind"]], n["name"]), [])
        references.append({"node_id": n["id"], "name": n["name"], "span": n["span"],
                           "candidate_definitions": list(matches),
                           "status": "unique_candidate" if len(matches) == 1 else
                                     "ambiguous" if matches else "unresolved"})
        if len(matches) == 1:
            edges.append({"source": n["id"], "target": matches[0], "kind": "named_reference"})
    return {"schema": "code-analyzer.atlas.ieee716-1995.signal-dependencies@1",
            "status": "partial_named_reference_candidates", "definitions": vertices,
            "references": references, "edges": edges, "semantic_linkage_verified": False}
