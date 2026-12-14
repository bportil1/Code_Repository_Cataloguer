"""Native Python syntax, projected into the common flat syntax-tree contract.

No code is imported, compiled for execution, or executed. Native AST source
positions are UTF-8 byte columns; the common contract uses Unicode offsets.
"""
from __future__ import annotations

import ast
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
from io import BytesIO
import math
import re
import sys
import tokenize

from .contracts import SYNTAX_TREE_SCHEMA


def decode_python_source(raw: bytes) -> tuple[str, str]:
    """Honor Python's encoding declaration and BOM; retain original newlines."""
    encoding, _ = tokenize.detect_encoding(BytesIO(raw).readline)
    return raw.decode(encoding), encoding


class SourcePositions:
    def __init__(self, text: str):
        self.text = text
        self.starts = [0, *(match.end() for match in re.finditer(r'\r\n|\r|\n', text))]
        self.byte_columns: dict[int, dict[int, int]] = {}

    def point(self, offset: int) -> dict:
        line = bisect_right(self.starts, offset)
        return {"offset": offset, "line": line, "column": offset - self.starts[line - 1] + 1}

    def span(self, start: int, end: int) -> dict:
        return {"start": self.point(start), "end": self.point(end)}

    def native_offset(self, line: int, column: int) -> int:
        if line not in self.byte_columns:
            start = self.starts[line - 1]
            end = self.starts[line] if line < len(self.starts) else len(self.text)
            columns = {0: start}
            byte = 0
            for index, char in enumerate(self.text[start:end], start + 1):
                byte += len(char.encode('utf-8'))
                columns[byte] = index
            self.byte_columns[line] = columns
        return self.byte_columns[line][column]

    def native_range(self, node: ast.AST) -> tuple[int, int] | None:
        try:
            return (self.native_offset(node.lineno, node.col_offset),
                    self.native_offset(node.end_lineno, node.end_col_offset))
        except (AttributeError, KeyError, IndexError, TypeError):
            return None

    def diagnostic_span(self, exc: SyntaxError) -> dict | None:
        # SyntaxError offsets are character columns, not AST byte columns.
        line, col = exc.lineno, exc.offset
        if not line or not col or not 1 <= line <= len(self.starts) or col < 1:
            return None
        def offset(l, c):
            if not l or not c or not 1 <= l <= len(self.starts) or c < 1:
                return None
            end = self.starts[l] if l < len(self.starts) else len(self.text)
            return min(self.starts[l - 1] + c - 1, end)
        start = offset(line, col)
        end = offset(exc.end_lineno, exc.end_offset)
        return self.span(start, max(start, end if end is not None else start))


def _scalar(value):
    """Lossless JSON-safe representation of the native AST scalar vocabulary."""
    if value is Ellipsis:
        return {"python_type": "ellipsis"}
    if isinstance(value, bytes):
        return {"python_type": "bytes", "hex": value.hex()}
    if isinstance(value, complex):
        return {"python_type": "complex", "real": _scalar(value.real), "imag": _scalar(value.imag)}
    if isinstance(value, float) and not math.isfinite(value):
        return {"python_type": "float", "value": repr(value)}
    # JSON clients cannot exactly represent arbitrary Python integers.
    if type(value) is int and abs(value) > 2**53 - 1:
        try:
            return {"python_type": "int", "decimal": str(value)}
        except ValueError:
            # CPython can parse enormous hexadecimal literals but limits
            # decimal conversion. Preserve the value without changing runtime settings.
            return {"python_type": "int", "hex": hex(value)}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise ValueError(f"Unexpected native AST field value: {type(value).__name__}")


def build_python_syntax(text: str, *, relative_path: str) -> dict:
    positions = SourcePositions(text)
    nodes: list[dict] = []
    envelopes: list[tuple[int, int] | None] = []
    parent_indexes: list[int | None] = []
    diagnostics = []
    try:
        root = ast.parse(text, filename=relative_path, type_comments=True)
    except SyntaxError as exc:
        diagnostics.append({"code": "PYTHON_SYNTAX_ERROR", "severity": "error",
                            "message": exc.msg, "span": positions.diagnostic_span(exc)})
    else:
        # An AST object (notably an operator/context singleton) may be reused
        # in multiple positions. Identities refer to occurrences, not objects.
        pending = [(root, None, None, None)]
        while pending:
            native, parent, field, field_index = pending.pop()
            index = len(nodes)
            node_id = f"pyast-{index + 1:06d}"
            native_range = positions.native_range(native)
            if native_range is not None and not 0 <= native_range[0] <= native_range[1] <= len(text):
                raise ValueError("Native AST source position is invalid")
            kind = type(native).__name__
            name = next((v for key in ('name', 'id', 'arg', 'attr')
                         if isinstance(v := getattr(native, key, None), str)), kind)
            record = {"id": node_id, "parent_id": nodes[parent]["id"] if parent is not None else None,
                      "kind": kind, "name": name, "status": "native_syntax",
                      "syntax_role": "statement" if isinstance(native, ast.stmt) else "syntax",
                      "field": field, "field_index": field_index, "fields": {},
                      "native_span": positions.span(*native_range) if native_range is not None else None}
            nodes.append(record)
            envelopes.append(native_range)
            parent_indexes.append(parent)
            children = []
            for key, value in ast.iter_fields(native):
                if isinstance(value, ast.AST):
                    children.append((value, index, key, None))
                    record['fields'][key] = {"ast_child": True}
                elif isinstance(value, list):
                    items = []
                    for i, item in enumerate(value):
                        if isinstance(item, ast.AST):
                            children.append((item, index, key, i))
                            items.append({"ast_child": True})
                        else:
                            items.append(_scalar(item))
                    record['fields'][key] = items
                else:
                    record['fields'][key] = _scalar(value)
            pending.extend(reversed(children))
        # Native definition spans exclude decorators, and some container nodes
        # have no location. Compute a containment envelope bottom-up while
        # preserving the exact native span separately.
        for index in range(len(nodes) - 1, -1, -1):
            parent = parent_indexes[index]
            child = envelopes[index]
            if parent is not None and child is not None:
                existing = envelopes[parent]
                envelopes[parent] = child if existing is None else (min(existing[0], child[0]), max(existing[1], child[1]))
        envelopes[0] = (0, len(text))
        for index, node in enumerate(nodes):
            envelope = envelopes[index]
            if envelope is None:
                parent = parent_indexes[index]
                # Context-only span is for graph containment, never navigation.
                anchor = nodes[parent]['span']['start']['offset']
                node['span'] = positions.span(anchor, anchor)
                node['span_quality'] = 'context_only'
                node['navigation_span'] = None
            else:
                node['span'] = positions.span(*envelope)
                node['navigation_span'] = node['native_span'] or node['span']
                node['span_quality'] = 'native' if node['native_span'] else 'derived_envelope'
    return {"schema": SYNTAX_TREE_SCHEMA, "language": "python",
            "root_ids": [nodes[0]['id']] if nodes else [], "nodes": nodes,
            "diagnostics": diagnostics,
            "summary": {"node_count": len(nodes), "node_kinds": dict(Counter(n['kind'] for n in nodes)),
                        "native_span_count": sum(n['native_span'] is not None for n in nodes),
                        "context_only_count": sum(n['span_quality'] == 'context_only' for n in nodes),
                        "syntax_parsed": not diagnostics, "semantics_verified": False},
            "configuration": {"parser": "python.ast", "python_version": sys.version.split()[0], "type_comments": True},
            "source": {"decoded_length": len(text), "decoded_text_sha256_utf8": sha256(text.encode('utf-8')).hexdigest()}}
