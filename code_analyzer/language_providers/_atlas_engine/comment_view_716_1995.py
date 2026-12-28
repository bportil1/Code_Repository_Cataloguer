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


def lexical_comment_candidates(source):
    """Flag-column candidates for profiles without a retained comment view.

    Uses the 1995 bootstrap scanner as a lexical aid. This is not a claim of
    conformance for other dialects or of complete comment recognition.
    """
    from dataclasses import asdict
    from .lexer_716_1995 import Standard1995Scanner
    from .lexer import LexerConfig
    from .tokens import TokenKind
    scanner = Standard1995Scanner(source, LexerConfig())
    scanner.scan()
    records = []
    previous = None
    for token in scanner.tokens:
        if token.kind == TokenKind.COMMENT:
            branch = (previous is not None and previous.kind == TokenKind.FLAG
                      and previous.lexeme == "B" and previous.span.end.offset == token.span.start.offset)
            start = previous.span.start if branch else token.span.start
            span = {"start": asdict(start), "end": asdict(token.span.end)}
            text = source[start.offset:token.span.end.offset]
            records.append({"id": "comment-candidate-" + str(start.offset),
                            "kind": "branch" if branch else "comment", "span": span,
                            "text": text, "terminated": text.endswith("$"),
                            "following_statement_id": None})
        previous = token
    return {"schema": "code-analyzer.atlas.comment-candidates@1", "records": records,
            "status": "unvalidated_flag_column_candidates",
            "basis": "ieee716_1995_bootstrap_scanner"}
