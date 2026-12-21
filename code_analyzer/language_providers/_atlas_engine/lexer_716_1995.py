"""1995 flagged-comment scanner (§15.3.2), within the partial lexical bootstrap.

C-commentary is a single atomic trivia token. A B flag is preserved separately
from its commentary because its branch-destination meaning is NOT trivia.
Source, including physical newlines and dollar delimiters, round-trips exactly.
This is not a grammar validator; fixed fields and branch-target checking follow
in ATLAS95-04 and the control/semantic sprints.
"""
import re

from .lexer import _Scanner
from .tokens import LexDiagnostic, SourceSpan, Token, TokenKind

_WORD = re.compile(r"[A-Z][A-Z0-9]*")
# IEEE 716-1995 §15.2: decimal integers, fixed point (digits on both
# sides of the point), and exponent forms. Unary signs are operators so that
# the grammar can distinguish e.g. subtraction from a signed literal.
_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?(?:E[+-]?[0-9]+)?")
# The C character-string prefix allows blanks before the opening quote.
# B/O/X digital numerals are typed literals (§§15.2(d–f), 15.10.1).
_TYPED_QUOTE = re.compile(r"(?P<prefix>[BOX])'|C[ \t]*'")
_PUNCT = frozenset("(),.;[]{}$#@?\\:\"_`")
_OPERATORS = frozenset("+-*/=<>!&|^~%")


class Standard1995Scanner(_Scanner):
    """Source-preserving bootstrap scanner, not a complete IEEE lexer."""

    def flagged_commentary(self, flag: str) -> None:
        """Consume flag-column C/B statement through its FIRST dollar terminator.

        These statements are not quoted expressions: an apostrophe has no
        special protective role, and physical newlines may occur in commentary.
        A missing '$' is a lexical error, not permission to interpret words in
        the commentary as executable tokens. B remains a separate flag token.
        """
        start = self.index
        close = self.source.find("$", start + 1)
        end = len(self.source) if close < 0 else close + 1
        if flag == "B":
            self.emit(TokenKind.FLAG, start + 1)
            if self.index < end:
                self.emit(TokenKind.COMMENT, end)
            span = SourceSpan(self.tokens[-2].span.start, self.tokens[-1].span.end)
        else:
            self.emit(TokenKind.COMMENT, end)
            span = self.tokens[-1].span
        if close < 0:
            self.diagnostics.append(LexDiagnostic(
                "IEEE1995_UNTERMINATED_COMMENTARY", "error",
                "Flagged commentary has no dollar terminator (§15.3.2.4)", span))

    def scan(self):
        text, size = self.source, len(self.source)
        between_statements = True
        while self.index < size:
            i, ch = self.index, text[self.index]
            if ch in "\r\n":
                self.emit(TokenKind.NEWLINE, i + (2 if text.startswith("\r\n", i) else 1))
                continue
            if ch in " \t":
                end = i + 1
                while end < size and text[end] in " \t":
                    end += 1
                self.emit(TokenKind.WHITESPACE, end)
                continue
            if between_statements and self.column == 1 and ch in "BC":
                self.flagged_commentary(ch)
                # A complete C or B statement does not begin an executable
                # statement. The next flag must start at physical column one.
                continue
            if between_statements and self.column == 1 and ch == "E":
                self.emit(TokenKind.FLAG, i + 1)
                between_statements = False
                continue
            between_statements = False
            if ch == "$":
                self.emit(TokenKind.PUNCTUATION, i + 1)
                between_statements = True
            elif (typed := _TYPED_QUOTE.match(text, i)) is not None:
                prefix = text[i]
                open_quote = typed.end() - 1
                end = text.find("'", open_quote + 1)
                # $ and physical newlines are not swallowed by unterminated
                # literals: they are statement boundaries and diagnostics.
                boundary = min((j for j in (text.find("$", open_quote + 1),
                                            text.find("\r", open_quote + 1),
                                            text.find("\n", open_quote + 1)) if j >= 0), default=size)
                closed = end >= 0 and end < boundary
                limit = end + 1 if closed else boundary
                body = text[open_quote + 1:end] if closed else ""
                valid = prefix not in "BOX" or bool(body) and all(
                    c in {"B": "01", "O": "01234567", "X": "0123456789ABCDEF"}[prefix]
                    for c in body)
                self.emit(TokenKind.NUMBER if prefix in "BOX" else TokenKind.STRING, limit,
                          code=("IEEE1995_UNTERMINATED_TYPED_LITERAL" if not closed else
                                "IEEE1995_INVALID_DIGITAL_NUMBER" if not valid else ""),
                          message=("Typed literal has no closing apostrophe before the statement boundary"
                                   if not closed else "Digital literal contains invalid or missing digits"
                                   if not valid else ""))
            elif ch == "'":
                end = text.find("'", i + 1)
                boundary = min((j for j in (text.find("$", i + 1), text.find("\r", i + 1),
                                            text.find("\n", i + 1)) if j >= 0), default=size)
                closed = end >= 0 and end < boundary
                self.emit(TokenKind.STRING, end + 1 if closed else boundary,
                          code="" if closed else "IEEE1995_UNTERMINATED_QUOTE",
                          message="" if closed else "Unterminated apostrophe-delimited label")
            elif (match := _NUMBER.match(text, i)) is not None:
                self.emit(TokenKind.NUMBER, match.end())
            elif (match := _WORD.match(text, i)) is not None:
                self.emit(TokenKind.IDENTIFIER, match.end())
            elif ch in _PUNCT:
                self.emit(TokenKind.PUNCTUATION, i + 1)
            elif ch in _OPERATORS:
                self.emit(TokenKind.OPERATOR, i + 1)
            else:
                self.emit(TokenKind.UNKNOWN, i + 1, code="IEEE1995_UNCLASSIFIED_CHARACTER",
                          message="Character outside bootstrap lexical coverage")
        end = self.pos()
        self.tokens.append(Token(TokenKind.EOF, "", SourceSpan(end, end)))
        from .statement_716_1995 import inspect_fields
        from .tokens import LexResult
        _, problems = inspect_fields(self.source, LexResult("<memory>", len(self.source), tuple(self.tokens), tuple(self.diagnostics)))
        self.diagnostics.extend(problems)
