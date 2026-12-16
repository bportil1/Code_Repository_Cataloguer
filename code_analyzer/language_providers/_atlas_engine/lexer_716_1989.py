"""Partial C/ATLAS scanner, IEEE Std 716-1989 §§3.2, 15.1–15.4, 18.5.4.1–3.

Independent implementation from the locally supplied standard (printed pp.
15-1–15-6, 18-49–18-52). No standard reproduction or conformance claim.
Contextual vocabulary, name/label distinctions, statement placement, number
inheritance and expression grammar belong to subsequent grammar passes.
"""
from __future__ import annotations

import re

from .lexer import _Scanner
from .tokens import LexDiagnostic, SourcePosition, SourceSpan, Token, TokenKind

# §18.5.4.2: the sign is left separate for contextual expression parsing.
_DECIMAL = re.compile(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:E[+-]?[0-9]+)?')
_WORD = re.compile(r'[A-Za-z][A-Za-z0-9]*')
_HEADER = re.compile(r'(?:[ E](?:[0-9]{4}| {4})[0-9]{2}| {7}) +')
_BASE_DIGITS = {'B': frozenset('01'), 'O': frozenset('01234567'),
                'X': frozenset('0123456789ABCDEF')}
# Keep context-sensitive punctuation separate; do not import generic C-like
# operators, and do not guess whether a hyphen is a word separator or minus.
_PUNCT = frozenset('(),.;[]{}$#@?\\:"_`')
_OP = frozenset('+-*/=<>!&|^~%')


class Standard1989Scanner(_Scanner):
    """Lossless lexical recovery with explicit standard-profile diagnostics."""

    def issue(self, code, message, span, severity='error'):
        self.diagnostics.append(LexDiagnostic(code, severity, message, span))

    def emit(self, kind, end, **kwargs):
        super().emit(kind, end, **kwargs)
        token = self.tokens[-1]
        # Physical newlines are a source-layout convention. Actual controls
        # and non-ASCII data are retained but are not standard lexical text.
        if any(not (32 <= ord(c) <= 126 or c in '\r\n') for c in token.lexeme):
            self.issue('IEEE1989_CHARACTER_SET',
                       'Non-printable or non-ASCII source character (§15.1, §18.5.4.1); retained for review',
                       token.span)

    def quoted(self, prefix):
        text, i = self.source, self.index
        start = i + len(prefix) + 1
        end = start
        while end < len(text) and text[end] not in "'\r\n$":
            end += 1
        closed = end < len(text) and text[end] == "'"
        body = text[start:end]
        kind = TokenKind.NUMBER if prefix in _BASE_DIGITS else TokenKind.STRING
        self.emit(kind, end + int(closed))
        span = self.tokens[-1].span
        if not closed:
            self.issue('IEEE1989_UNTERMINATED_QUOTE',
                       'Apostrophe-delimited field incomplete before line or statement end (§18.5.4.2)', span)
        if prefix in _BASE_DIGITS and (not body or any(c not in _BASE_DIGITS[prefix] for c in body)):
            self.issue('IEEE1989_DIGITAL_LITERAL',
                       'Invalid or empty base-prefixed digital number (§18.5.4.2)', span)
        # Quoted labels and names overlap lexically. Validate their exact
        # allowed character subsets later in the enclosing production.

    def scan(self):
        text, size = self.source, len(self.source)
        awaiting_header = True
        while self.index < size:
            i, ch = self.index, text[self.index]
            if ch in '\r\n':
                self.emit(TokenKind.NEWLINE, i + (2 if text.startswith('\r\n', i) else 1))
                continue
            if awaiting_header:
                if self.column == 1 and ch in 'BC':
                    # B/C are commentary only in the flag column between
                    # statements. Quotation marks have no delimiter role here.
                    close = text.find('$', i + 1)
                    if close < 0:
                        self.emit(TokenKind.COMMENT, size, code='IEEE1989_UNTERMINATED_COMMENTARY',
                                  message='B/C commentary missing dollar terminator (§15.3)')
                    else:
                        self.emit(TokenKind.COMMENT, close + 1)
                    continue
                match = _HEADER.match(text, i) if self.column == 1 else None
                if match and match.end() < size and text[match.end()] not in "\r\n":
                    if ch == 'E':
                        self.emit(TokenKind.FLAG, i + 1)
                    else:
                        self.emit(TokenKind.WHITESPACE, i + 1)
                    digits_start = i + 1
                    if text[digits_start:i+5] == '    ':
                        self.emit(TokenKind.WHITESPACE, i + 5)
                        digits_start = i + 5
                    if text[digits_start:i+7].isdigit():
                        self.emit(TokenKind.NUMBER, i + 7)
                    else:
                        self.emit(TokenKind.WHITESPACE, i + 7)
                    self.emit(TokenKind.WHITESPACE, match.end())
                    awaiting_header = False
                    continue
                # Blank physical lines and trailing whitespace are layout,
                # not phantom statements. Recovery keeps malformed headers.
                line_end = i
                while line_end < size and text[line_end] in ' \t':
                    line_end += 1
                if line_end == size or text[line_end] in '\r\n':
                    self.emit(TokenKind.WHITESPACE, line_end)
                    continue
                awaiting_header = False
                # Mark exact offending character; do not silently reinterpret
                # the source as a generic dialect.
                pos = self.pos()
                self.issue('IEEE1989_FIXED_FIELD',
                           'Statement lacks the fixed flag/number field and separating blank (§15.3, §18.5.4.3); recovery only',
                           SourceSpan(pos, SourcePosition(i+1, pos.line, pos.column+1)), 'warning')
            if ch in ' \t':
                end = i + 1
                while end < size and text[end] in ' \t':
                    end += 1
                self.emit(TokenKind.WHITESPACE, end)
            elif ch == '$':
                self.emit(TokenKind.PUNCTUATION, i + 1)
                awaiting_header = True
            elif ch == "'" or (ch in 'BOXC' and text.startswith("'", i+1)):
                self.quoted('' if ch == "'" else ch)
            elif (number := _DECIMAL.match(text, i)) is not None:
                self.emit(TokenKind.NUMBER, number.end())
            elif (word := _WORD.match(text, i)) is not None:
                self.emit(TokenKind.IDENTIFIER, word.end())
            elif ch in _OP:
                self.emit(TokenKind.OPERATOR, i + 1)
            elif ch in _PUNCT:
                self.emit(TokenKind.PUNCTUATION, i + 1)
            else:
                self.emit(TokenKind.UNKNOWN, i + 1, code='IEEE1989_UNCLASSIFIED_CHARACTER',
                          message='Unclassified character in partial standard lexer')
        end = self.pos()
        self.tokens.append(Token(TokenKind.EOF, '', SourceSpan(end, end)))
