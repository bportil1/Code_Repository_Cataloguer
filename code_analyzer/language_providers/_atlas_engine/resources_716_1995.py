"""Static file-resource relationships in the partial 1995 AST."""
_ACCESS = {"input_statement": "read", "output_statement": "write",
           "enable_file_access_statement": "enable",
           "disable_file_access_statement": "disable"}


def build_resource_graph(ast):
    nodes = {n["id"]: n for n in ast["nodes"]}

    def ancestor(node, kinds):
        parent = node.get("parent_id")
        seen = set()
        while parent in nodes and parent not in seen:
            seen.add(parent)
            current = nodes[parent]
            if current["kind"] in kinds:
                return current
            parent = current.get("parent_id")
        return None

    resources = {}
    statements = {}
    edges = []
    unresolved = []
    for n in nodes.values():
        if n["kind"] != "file_reference":
            continue
        statement = ancestor(n, _ACCESS)
        unit = ancestor(n, {"program_structure", "module_structure"})
        if not statement or not unit:
            unresolved.append({"node_id": n["id"], "name": n["name"]})
            continue
        key = (unit["id"], n["name"])
        if key not in resources:
            resources[key] = {"id": "resource-" + n["id"], "name": n["name"],
                              "unit_id": unit["id"], "kind": "file_name_candidate"}
        statements[statement["id"]] = {"id": statement["id"], "kind": statement["kind"],
                                        "span": statement["span"]}
        edges.append({"source": statement["id"], "target": resources[key]["id"],
                      "kind": _ACCESS[statement["kind"]], "reference_node_id": n["id"]})
    return {"schema": "code-analyzer.atlas.ieee716-1995.resource-graph@1",
            "status": "partial_named_resource_candidates",
            "resources": list(resources.values()), "statements": list(statements.values()),
            "edges": edges, "unresolved": unresolved, "resource_binding_verified": False}
