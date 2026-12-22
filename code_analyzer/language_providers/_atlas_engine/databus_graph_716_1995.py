"""Static relationships between named databus configuration candidates."""
import re

_LABEL = re.compile(r"'(?:[^']|'')+'")


def build_databus_graph(ast, source):
    nodes = {n["id"]: n for n in ast["nodes"]}
    configurations, statements, edges, unresolved = {}, [], [], []

    def unit_of(node):
        parent = node.get("parent_id")
        seen = set()
        while parent in nodes and parent not in seen:
            seen.add(parent)
            current = nodes[parent]
            if current["kind"] in ("program_structure", "module_structure"):
                return parent
            parent = current.get("parent_id")
        return None

    for n in nodes.values():
        if n["kind"] != "databus_field_candidate" or n.get("field") != "configuration":
            continue
        parent = nodes.get(n.get("parent_id"), {})
        unit = unit_of(n)
        if not parent or not unit:
            unresolved.append({"node_id": n["id"], "reason": "missing_owner"})
            continue
        span = n["span"]
        text = source[span["start"]["offset"]:span["end"]["offset"]].strip()
        statements.append({"id": parent["id"], "kind": parent["kind"], "span": parent["span"]})
        if not _LABEL.fullmatch(text):
            unresolved.append({"node_id": n["id"], "reason": "configuration_expression"})
            continue
        key = (unit, text)
        if key not in configurations:
            configurations[key] = {"id": "configuration-" + n["id"], "name": text,
                                   "unit_id": unit, "kind": "configuration_name_candidate"}
        edges.append({"source": parent["id"], "target": configurations[key]["id"],
                      "kind": "configuration_reference", "reference_node_id": n["id"]})
    return {"schema": "code-analyzer.atlas.ieee716-1995.databus-graph@1",
            "status": "partial_named_candidates", "configurations": list(configurations.values()),
            "statements": statements, "edges": edges, "unresolved": unresolved,
            "protocol_semantics_verified": False}
