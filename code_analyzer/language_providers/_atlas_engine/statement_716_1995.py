"""IEEE 716-1995 statement header observations (§§3.2, 15.3, 18.6.14).

This is a lossless *lexical* field projector, not a full grammar parser.
No semantic validity is inferred from a recognized verb or field separator.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .tokens import LexDiagnostic, LexResult, SourceSpan, TokenKind

# Grammar 18.6.14: fstatno := { E | blank } statno;
# statno := four digits + two digits | four blanks + two digits | six blanks.
_SIX_DIGITS = re.compile(r"[0-9]{6}\Z")
_STEP_ONLY = re.compile(r" {4}[0-9]{2}\Z")
_SPACE_NUMBER = " " * 6


@dataclass(frozen=True)
class StatementFields:
    span: SourceSpan
    flag: str
    statement_number: str | None
    test_number: str | None
    step_number: str | None
    number_form: str
    verb: str | None
    separator_count: int
    terminated: bool
    kind: str

    def to_dict(self):
        return {**asdict(self), "span": asdict(self.span)}


def inspect_fields(source: str, lexed: LexResult):
    """Return field observations and diagnostics using exact original spans.

    The first seven fixed columns are recognized without guessing a number
    from arbitrary later tokens. Blank rows and inter-statement whitespace
    remain in the source; C/B flagged commentary is not executable syntax.
    """
    records = []
    issues = []
    current = []
    b_pending = None

    def report(code, message, span):
        issues.append(LexDiagnostic(code, "error", message, span))

    def consume(parts, terminated):
        nonlocal b_pending
        if not parts:
            return
        significant = [t for t in parts if t.kind not in
                       (TokenKind.WHITESPACE, TokenKind.NEWLINE)]
        if not significant:
            return
        beginning = next(t for t in parts if t.kind not in (TokenKind.WHITESPACE, TokenKind.NEWLINE))
        ending = parts[-1]
        full = SourceSpan(beginning.span.start, ending.span.end)
        # The first actual physical line of a statement starts in column one.
        line_start = source.rfind("\n", 0, beginning.span.start.offset) + 1
        if beginning.span.start.column == 1 and beginning.kind == TokenKind.COMMENT:
            flag = "C"
            kind = "comment"
        elif beginning.span.start.column == 1 and beginning.kind == TokenKind.FLAG and beginning.lexeme == "B":
            flag, kind = "B", "branch_comment"
        else:
            flag, kind = "", "executable"
        if kind != "executable":
            if flag == "B":
                b_pending = full
            records.append(StatementFields(full, flag, None, None, None, "none", None, 0, terminated, kind))
            return

        # A statement's initial fixed fields begin at its physical first column.
        # The first column may be a space (normal) or E (entry). Do not infer
        # an E from an identifier inside the statement.
        first = source[line_start:line_start+1]
        flag = first if first == "E" else " " if first == " " else "?"
        if flag == "?":
            report("IEEE1995_INVALID_FLAG", "Expected space or E in the first statement column (§15.3.2)", beginning.span)
        field = source[line_start+1:line_start+7]
        form, number, test, step = "invalid", None, None, None
        if _SIX_DIGITS.fullmatch(field):
            form, number, test, step = "full", field, field[:4], field[4:]
        elif _STEP_ONLY.fullmatch(field):
            form, number, step = "step_only", field, field[-2:]
        elif field == _SPACE_NUMBER:
            form = "blank"
        else:
            report("IEEE1995_INVALID_STATNO", "Statement number must be six fixed columns: dddddd, four spaces and dd, or six spaces (§15.3.1)", beginning.span)
        if b_pending is not None:
            if form != "full":
                report("IEEE1995_B_TARGET_MISSING_NUMBER", "Statement following B commentary requires a non-null statement number (§15.3.2)", full)
            b_pending = None
        if flag == "E" and form == "blank":
            # E is allowed as a standalone flag; grammar validation follows.
            pass

        head = [t for t in parts if t.span.start.offset >= line_start+7
                and t.kind not in (TokenKind.WHITESPACE, TokenKind.NEWLINE, TokenKind.FLAG,
                                   TokenKind.COMMENT, TokenKind.EOF)]
        verb_parts = []
        for t in head:
            if t.lexeme in (",", "$"):
                break
            verb_parts.append(t)
        verb = " ".join(t.lexeme for t in verb_parts).strip() or None
        separators = sum(t.kind == TokenKind.PUNCTUATION and t.lexeme == "," for t in head)
        if verb is None and form != "invalid":
            report("IEEE1995_MISSING_VERB", "Executable statement has no verb field (§3.2.3)", full)
        records.append(StatementFields(full, flag, number, test, step, form, verb, separators, terminated, kind))

    # Token boundaries drive statement boundaries. C comments contain their
    # own dollar terminator; they are not split into executable statements.
    for token in lexed.tokens:
        if token.kind == TokenKind.EOF:
            break
        if not current and token.kind in (TokenKind.WHITESPACE, TokenKind.NEWLINE):
            continue
        current.append(token)
        is_comment_end = token.kind == TokenKind.COMMENT and token.lexeme.endswith("$")
        is_terminator = token.kind == TokenKind.PUNCTUATION and token.lexeme == "$"
        if is_comment_end or is_terminator:
            consume(current, True)
            current = []
    if current and any(t.kind not in (TokenKind.WHITESPACE, TokenKind.NEWLINE) for t in current):
        consume(current, False)
        # A comment may already have a dedicated unterminated diagnostic.
        if not any(t.kind == TokenKind.COMMENT for t in current):
            report("IEEE1995_UNTERMINATED_STATEMENT", "Statement is missing the $ terminator (§3.2.6)",
                   SourceSpan(current[0].span.start, current[-1].span.end))
    if b_pending is not None and not any(d.code == "IEEE1995_UNTERMINATED_COMMENTARY" for d in lexed.diagnostics):
        report("IEEE1995_B_TARGET_MISSING", "B flag has no following executable statement (§15.3.2)", b_pending)
    return tuple(records), tuple(issues)
