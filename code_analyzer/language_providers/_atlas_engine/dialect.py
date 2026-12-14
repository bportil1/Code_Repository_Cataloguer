"""Explicit lexical/structural settings, never inferred dialect certification.

The named presets are delimiter conventions only. They do not identify an
IEEE standard or a vendor language. All settings are local to one analysis.
"""
from __future__ import annotations

from .analysis import AnalysisConfig
from .lexer import LexerConfig
from .hierarchy import BlockRule, DEFAULT_BLOCK_RULES
from .parser import ParseConfig

_PRESETS = {"dollar": ("$",), "semicolon": (";",), "mixed": ("$", ";")}
_FIELDS = {"profile", "terminators", "line_comments", "block_comments",
           "doubled_quote_escape", "backslash_quote_escape", "strict", "block_rules"}


def _strings(value, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{label} must be an array of strings")
    return tuple(value)


def _boolean(data: dict, name: str, default: bool) -> bool:
    value = data.get(name, default)
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a boolean")
    return value


def analysis_config_from_dialect(data: dict | None = None) -> AnalysisConfig:
    """Validate JSON-safe settings without accepting arbitrary provider options."""
    if data is None:
        return AnalysisConfig()
    if not isinstance(data, dict) or set(data) - _FIELDS:
        raise ValueError("dialect must be an object containing supported parser settings")
    profile = data.get("profile", "dollar")
    if not isinstance(profile, str) or profile not in (*_PRESETS, "custom"):
        raise ValueError("profile must be dollar, semicolon, mixed or custom")
    if profile == "custom":
        terminators = _strings(data.get("terminators"), "terminators")
    else:
        if "terminators" in data:
            raise ValueError("select custom profile to specify terminators")
        terminators = _PRESETS[profile]
    blocks = data.get("block_comments", [])
    if not isinstance(blocks, list):
        raise ValueError("block_comments must be an array of [start, end] pairs")
    pairs = tuple(_strings(pair, "block comment pair") for pair in blocks)
    if any(len(pair) != 2 for pair in pairs):
        raise ValueError("block_comments must contain [start, end] pairs")
    lexer = LexerConfig(
        line_comments=_strings(data.get("line_comments", []), "line_comments"),
        block_comments=pairs,
        doubled_quote_escape=_boolean(data, "doubled_quote_escape", True),
        backslash_quote_escape=_boolean(data, "backslash_quote_escape", False),
    )
    parser = ParseConfig(terminators=terminators, strict=_boolean(data, "strict", False))
    parser.validate_lexer(lexer)
    rules = DEFAULT_BLOCK_RULES
    if "block_rules" in data:
        raw = data["block_rules"]
        if not isinstance(raw, list) or any(not isinstance(rule, dict) or set(rule) != {"opener", "closer"} for rule in raw):
            raise ValueError("block_rules must be an array of {opener, closer} objects")
        rules = tuple(BlockRule(**rule) for rule in raw)
    return AnalysisConfig(lexer=lexer, parser=parser, block_rules=rules)
