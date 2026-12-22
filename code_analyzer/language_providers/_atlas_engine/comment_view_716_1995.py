"""Source-anchored comment records from the lossless 1995 CST."""
from ..python_syntax import SourcePositions


def comment_records(cst, source):
    positions = SourcePositions(source)
    records = []
    following = None
    for item in reversed(cst["children"]):
        kind = item["kind"]
        if kind == "statement":
            following = item.get("id")
        elif kind in ("comment_statement", "branch_comment_statement"):
            pending = list(reversed(item.get("children", ())))
            token = None
            while pending:
                part = pending.pop()
                if part.get("token_kind") == "comment":
                    token = part
                    break
                pending.extend(reversed(part.get("children", ())))
            if not token:
                continue
            start = token["span"]["start"]["offset"]
            end = token["span"]["end"]["offset"]
            branch = kind == "branch_comment_statement"
            if branch and start > 0 and source[start-1] == "B":
                start -= 1
            records.append({"id": "comment-" + item["id"], "kind": "branch" if branch else "comment",
                            "span": positions.span(start, end), "text": source[start:end],
                            "terminated": item.get("terminated", False),
                            "following_statement_id": following if branch else None})
    records.reverse()
    return {"schema": "code-analyzer.atlas.ieee716-1995.comments@1",
            "records": records, "status": "lossless_comment_candidates"}
