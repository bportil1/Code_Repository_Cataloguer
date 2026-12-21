"""Characterize the existing dialect difference without changing runtime behavior."""
from code_analyzer.language_providers._atlas_engine.analysis import analyze_source
from code_analyzer.language_providers._atlas_engine.dialect import analysis_config_from_dialect
from code_analyzer.language_providers._atlas_engine.lexer import lex_source


def test_commentary_dialect_baseline():
    source = 'C Example commentary with several words $\n 000001 CALCULATE, X $\n'
    generic = analysis_config_from_dialect({'profile': 'dollar'})
    legacy = analysis_config_from_dialect({'profile': 'ieee-716-1989'})
    generic_tokens = lex_source(source, config=generic.lexer).tokens
    legacy_tokens = lex_source(source, config=legacy.lexer).tokens
    assert any(t.kind.value == 'identifier' and t.lexeme == 'commentary' for t in generic_tokens)
    assert [t.lexeme for t in legacy_tokens if t.kind.value == 'comment'] == [source.splitlines()[0]]
    assert any(n['name'] == 'commentary' for n in analyze_source(source, config=generic).hierarchy.nodes)
    assert not any(n['name'] == 'commentary' for n in analyze_source(source, config=legacy).hierarchy.nodes)
