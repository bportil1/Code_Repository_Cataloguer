"""Static timing and event relationships from explicit AST references."""
_TIMED = {"read_timer_statement", "reset_timer_statement", "wait_for_statement",
          "do_simultaneous_statement", "do_timed_digital_statement"}
_EVENT_ACTIONS = {"enable_event_statement", "disable_event_statement"}
_NAMES = {"timer_name", "event_name", "event_interval_name", "event_indicator_name"}
_REFS = {"timer_reference", "event_reference"}


def build_timing_event_graph(ast, dependencies):
    nodes = {n["id"]: n for n in ast["nodes"]}
    vertices, edges, unresolved = {}, [], []

    def owner(node, kinds):
        parent = node.get("parent_id")
        seen = set()
        while parent in nodes and parent not in seen:
            seen.add(parent)
            current = nodes[parent]
            if current["kind"] in kinds:
                return current
            parent = current.get("parent_id")
        return None

    for n in nodes.values():
        if n["kind"] in _TIMED | _EVENT_ACTIONS | _NAMES:
            vertices[n["id"]] = {"id": n["id"], "kind": n["kind"],
                                 "name": n["name"], "span": n["span"]}
    refs = {r["node_id"]: r for r in dependencies["references"]}
    for n in nodes.values():
        if n["kind"] not in _REFS:
            continue
        action = owner(n, _TIMED | _EVENT_ACTIONS)
        definition = owner(n, {"identify_timer_statement", "identify_signal_based_event_statement",
                               "identify_event_based_event_statement", "identify_event_interval_statement",
                               "identify_event_indicator_statement", "identify_time_based_event_statement"})
        origin = action or definition
        if not origin:
            continue
        vertices[origin["id"]] = {"id": origin["id"], "kind": origin["kind"],
                                   "name": origin["name"], "span": origin["span"]}
        ref = refs.get(n["id"], {})
        matches = ref.get("candidate_definitions", [])
        if len(matches) == 1 and matches[0] in vertices:
            edges.append({"source": origin["id"], "target": matches[0],
                          "kind": "named_timing_reference", "reference_node_id": n["id"]})
        else:
            unresolved.append({"source": origin["id"], "reference_node_id": n["id"],
                               "name": n["name"], "status": ref.get("status", "unresolved")})
    return {"schema": "code-analyzer.atlas.ieee716-1995.timing-event-graph@1",
            "status": "partial_static_candidates", "nodes": list(vertices.values()),
            "edges": edges, "unresolved": unresolved,
            "temporal_order_verified": False,
            "limitations": ["Timing field expressions and scheduling are unmodeled",
                            "ALL selections and runtime event occurrences are unmodeled"]}
