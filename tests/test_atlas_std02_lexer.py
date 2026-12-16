"""Authored lexical fixtures for partial IEEE 716-1989 profile, not conformance suite."""
from dataclasses import replace

import pytest

from code_analyzer.language_providers._atlas_engine import (
    AnalysisConfig, LexerConfig, ParseConfig, TokenKind, analysis_config_from_dialect,
    analyze_source, analyze_file, lex_source, parse_source, validate_source,
)

CONFIG = analysis_config_from_dialect({'profile': 'ieee-716-1989'})


def scan(source):
    result = lex_source(source, config=CONFIG.lexer)
    assert ''.join(t.lexeme for t in result.tokens) == source
    for token in result.tokens:
        assert source[token.span.start.offset:token.span.end.offset] == token.lexeme
    assert result.tokens[-1].span.end.offset == len(source)
    return result


def test_fixed_fields_and_commentary_roundtrip():
    source = ("C arbitrary 'quotes and BEGIN, ATLAS PROGRAM\r\n"
              "comment continues $\r\n"
              " 123400 BEGIN, ATLAS PROGRAM 'TEST' $\r\n"
              "B branch comment $\r\n"
              "E    01 CALCULATE, 'A'=1 $\r\n"
              "        \r\n"
              "        CALCULATE, 'B'=2 $\r\n"
              " 123499 TERMINATE, ATLAS PROGRAM 'TEST' $\r\n"
              "C trailing $")
    tokens = scan(source)
    assert not tokens.diagnostics
    comments = [t for t in tokens.tokens if t.kind == TokenKind.COMMENT]
    assert len(comments) == 3 and comments[0].span.end.line == 2
    flags = [t for t in tokens.tokens if t.kind == TokenKind.FLAG]
    assert len(flags) == 1 and flags[0].span.start.column == 1
    result = analyze_source(source, config=CONFIG)
    assert result.parsed.to_source() == source
    assert len(result.parsed.statements) == 4
    assert [s.numeric_prefix_candidate for s in result.parsed.statements] == ['123400', '01', None, '123499']
    assert [s.head_candidate for s in result.parsed.statements] == ['BEGIN', 'CALCULATE', 'CALCULATE', 'TERMINATE']
    assert len(result.standard_evidence()['standard_boundary_observations']) == 2
    assert result.parsed.trailing_text.endswith('C trailing $')


def test_literal_forms_and_signs():
    source = "        CALCULATE, 'A'=B'01', O'17', X'AF', C'hi, (world)', -1.2E-3, .5, 3. $"
    result = scan(source)
    assert not result.diagnostics
    assert [t.lexeme for t in result.tokens if t.kind == TokenKind.NUMBER] == ["B'01'", "O'17'", "X'AF'", '1.2E-3', '.5', '3.']
    assert [t.lexeme for t in result.tokens if t.kind == TokenKind.STRING] == ["'A'", "C'hi, (world)'"]
    assert any(t.lexeme == '-' and t.kind == TokenKind.OPERATOR for t in result.tokens)


@pytest.mark.parametrize('literal', ["B'02'", "O'8'", "X'G'", "X''", "X'af'"])
def test_digital_invalid(literal):
    result = scan(f"        CALCULATE, 'A'={literal} $")
    assert 'IEEE1989_DIGITAL_LITERAL' in {d.code for d in result.diagnostics}


def test_recovery_and_commentary_context():
    source = " 123400 CALCULATE, 'X'=C'bad $\n 123401 CALCULATE, 'Y'=2 $\nC unfinished"
    data = validate_source(source, config=CONFIG)
    assert {d['code'] for d in data['diagnostics']} >= {'IEEE1989_UNTERMINATED_QUOTE', 'IEEE1989_UNTERMINATED_COMMENTARY'}
    assert len(analyze_source(source, config=CONFIG).parsed.statements) == 2
    assert scan(source).tokens[-2].kind == TokenKind.COMMENT
    continuation = "        CALCULATE,\nC'continued' $"
    assert not any(t.kind == TokenKind.COMMENT for t in scan(continuation).tokens)


def test_layout_and_characters():
    result = scan("\tCALCULATE, 'é'=1 $\n        \n        CALCULATE, 'A'=2 $")
    codes = {d.code for d in result.diagnostics}
    assert {'IEEE1989_FIXED_FIELD', 'IEEE1989_CHARACTER_SET'} <= codes
    assert len(analyze_source("        \n        CALCULATE, 'A'=2 $", config=CONFIG).parsed.statements) == 1
    assert not scan("        \n        CALCULATE, 'A'=2 $").diagnostics
    assert scan('B note about BEGIN $').tokens[0].kind == TokenKind.COMMENT


def test_profile_isolated_and_config_revision(tmp_path):
    source = "C note $\nE123400 CALCULATE, 'X'=X'AB' $\r\n"
    generic = lex_source(source)
    assert not any(t.kind in {TokenKind.FLAG, TokenKind.COMMENT} for t in generic.tokens)
    assert 'standard_profile' not in AnalysisConfig().lexical_configuration()['lexer']
    assert CONFIG.lexical_configuration()['standard_profile']['profile_revision'] == 10
    with pytest.raises(ValueError):
        replace(CONFIG, lexer=LexerConfig())
    with pytest.raises(ValueError):
        parse_source(source, config=ParseConfig(terminators=(';',)), lexer_config=CONFIG.lexer)
    file = tmp_path / 'sample.as'
    file.write_bytes(source.encode('ascii'))
    assert analyze_file(file, config=CONFIG).parsed.to_source() == source


def test_lossless_recovery_random_and_large_stream():
    import random
    rng = random.Random(7161989)
    alphabet = "ABCEX0123 '$,\r\n\t;é_[]()"
    for _ in range(200):
        scan(''.join(rng.choice(alphabet) for _ in range(rng.randrange(0, 200))))
    source = "        CALCULATE, 'A'=2 $\n" * 10000
    result = lex_source(source, config=CONFIG.lexer)
    assert sum(t.lexeme == '$' for t in result.tokens) == 10000
    assert not result.diagnostics
    assert ''.join(t.lexeme for t in result.tokens) == source
