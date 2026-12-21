"""Explicit lexical/structural settings, never inferred dialect certification.

Generic presets are delimiter conventions. Explicit standard profiles identify
a versioned, partial standard target, not certification. All settings are local.
"""
from __future__ import annotations

from .analysis import AnalysisConfig
from .standard_profiles import require_standard_profile
from .flow_config import flow_config_from_dict
from .lexer import LexerConfig
from .hierarchy import BlockRule, DEFAULT_BLOCK_RULES
from .parser import ParseConfig
from .semantics import SymbolConfig, CANDIDATE_DECLARATIONS, CANDIDATE_REFERENCES

_PRESETS = {"dollar": ("$",), "semicolon": (";",), "mixed": ("$", ";")}
_FIELDS = {"profile", "terminators", "line_comments", "block_comments",
           "doubled_quote_escape", "backslash_quote_escape", "strict", "block_rules", "symbols", "control_flow"}


def _strings(value, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{label} must be an array of strings")
    return tuple(value)


def _boolean(data: dict, name: str, default: bool) -> bool:
    value = data.get(name, default)
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a boolean")
    return value


def _symbol_rules(raw, label):
    if not isinstance(raw, list) or any(not isinstance(rule, dict) or set(rule) != {"kind", "head"}
            or not isinstance(rule["kind"], str) or not isinstance(rule["head"], str) for rule in raw):
        raise ValueError(f"{label} must be an array of kind/head objects")
    return tuple((rule["kind"], rule["head"]) for rule in raw)


def _symbol_config(data):
    fields = {"profile", "declaration_heads", "reference_introducers", "resource_hints",
              "lexical_name_matches", "case_sensitive", "scope_policy"}
    if not isinstance(data, dict) or set(data) - fields:
        raise ValueError("symbols must be an object containing supported candidate rules")
    profile = data.get("profile", "custom")
    if profile not in ("custom", "illustrative"):
        raise ValueError("symbol profile must be custom or illustrative")
    decls = CANDIDATE_DECLARATIONS if profile == "illustrative" else ()
    refs = CANDIDATE_REFERENCES if profile == "illustrative" else ()
    if "declaration_heads" in data:
        decls = _symbol_rules(data["declaration_heads"], "declaration_heads")
    if "reference_introducers" in data:
        refs = _symbol_rules(data["reference_introducers"], "reference_introducers")
    return SymbolConfig(declaration_heads=decls, reference_introducers=refs,
        resource_hints=_boolean(data, "resource_hints", True),
        lexical_name_matches=_boolean(data, "lexical_name_matches", True),
        case_sensitive=_boolean(data, "case_sensitive", False),
        scope_policy=data.get("scope_policy", "file"))


def analysis_config_from_dialect(data: dict | None = None) -> AnalysisConfig:
    """Validate JSON-safe settings without accepting arbitrary provider options."""
    if data is None:
        return AnalysisConfig()
    if not isinstance(data, dict) or set(data) - _FIELDS:
        raise ValueError("dialect must be an object containing supported parser settings")
    profile = data.get("profile", "dollar")
    if not isinstance(profile, str):
        raise ValueError("ATLAS profile must be a string")
    if profile not in (*_PRESETS, "custom"):
        standard = require_standard_profile(profile)
        if set(data) - {"profile", "strict"}:
            raise ValueError("Standard profile does not accept generic rule overrides; select a generic profile for custom rules")
        return AnalysisConfig(lexer=standard.lexer_config(),
                              parser=ParseConfig(terminators=standard.terminators,
                                                 separate_flagged_comments=profile == "ieee-716-1995",
                                                 strict=_boolean(data, "strict", False)),
                              block_rules=(), standard_profile=profile)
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
    return AnalysisConfig(lexer=lexer, parser=parser, block_rules=rules,
                          symbols=_symbol_config(data.get("symbols", {})),
                          control_flow=flow_config_from_dict(data.get("control_flow"), rules))
