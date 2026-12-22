"""Extract a source-anchored structural subtree without reparsing."""
from collections import defaultdict


def extract_subtree(ast, root_id, *, source=None):
    nodes = {n["id"]: n for n in ast["nodes"]}
    if len(nodes) != len(ast["nodes"]) or root_id not in nodes:
        raise ValueError("Invalid AST identity or unknown subtree root")
    children = defaultdict(list)
    for node in ast["nodes"]:
        children[node.get("parent_id")].append(node["id"])
    selected, pending = set(), [root_id]
    while pending:
        ident = pending.pop()
        if ident in selected:
            raise ValueError("Cycle in subtree")
        selected.add(ident)
        pending.extend(children[ident])
    root = nodes[root_id]
    result = []
    for node in ast["nodes"]:
        if node["id"] in selected:
            result.append({**node, "parent_id": None if node["id"] == root_id else node["parent_id"]})
    span = root["span"]
    excerpt = None
    if source is not None:
        start, end = span["start"]["offset"], span["end"]["offset"]
        if not 0 <= start <= end <= len(source):
            raise ValueError("Subtree span outside source")
        excerpt = source[start:end]
    return {"schema": "code-analyzer.atlas.ieee716-1995.subtree@1",
            "root_id": root_id, "original_parent_id": root.get("parent_id"),
            "span": span, "source_text": excerpt, "nodes": result,
            "status": "structural_extraction"}
