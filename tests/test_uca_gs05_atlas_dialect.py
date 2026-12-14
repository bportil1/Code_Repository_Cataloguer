"""Structural fixtures deliberately do not assert IEEE 716 conformance."""
from dataclasses import replace
from pathlib import Path

import pytest

from code_analyzer.atlas_graph_presentation import atlas_graph_view
from code_analyzer.language_providers.navigation import build_navigation_snapshot
from code_analyzer.language_providers._atlas_engine import (
    analyze_file, analyze_source, analysis_config_from_dialect, lex_source,
    parse_tokens, validate_file, validate_corpus,
)

FIXTURES = Path(__file__).parent / 'fixtures' / 'atlas'


def artifact(text, settings=None):
    return analyze_source(text, config=analysis_config_from_dialect(settings)).to_dict()


def test_dollar_fixture_counts_operations_groups_and_edges():
    file = FIXTURES / 'dollar.as'
    result = analyze_file(file)
    data = result.to_dict()
    assert result.parsed.to_source() == file.read_text()
    assert data['summary']['statement_count'] == data['summary']['terminated_count'] == 5
    assert data['summary']['operation_candidates_by_family'] == {'stimulus': 1, 'measurement': 1, 'evaluation': 1}
    assert data['coverage']['complete_punctuation_groups'] == 2
    assert data['coverage']['statement_heads'] == {'TEST': 1, 'APPLY': 1, 'MEASURE': 1, 'VERIFY': 1, 'END': 1}
    assert len(data['graph']['nodes']) > 5
    assert sum(e['relationship'] == 'adjacent_in_source' for e in data['graph']['edges']) == 4
    assert all(e['execution_semantics'] == 'unknown' for e in data['graph']['edges'])
    assert data['coverage']['grammar_validated_statement_count'] == 0
    assert not data['diagnostics']
    assert data['statements'][0]['numeric_prefix_candidate'] == '100'


def test_semicolon_fixture_comment_and_literal_tokens_do_not_split():
    source = (FIXTURES / 'semicolon.as').read_text()
    config = analysis_config_from_dialect({'profile': 'semicolon', 'line_comments': ['//'], 'block_comments': [['/*', '*/']]})
    result = analyze_source(source, config=config)
    data = result.to_dict()
    assert result.parsed.to_source() == source
    assert data['summary']['statement_count'] == data['summary']['terminated_count'] == 4
    assert data['summary']['operation_candidate_count'] == 2
    assert data['coverage']['observed_delimiter_tokens'] == {';': 4}
    assert data['configuration']['lexer']['block_comments'] == [['/*', '*/']]
    assert data['configuration']['lexer']['line_comments'] == ['//']
    assert data['diagnostics'] == []
    for stmt in data['statements']:
        span = stmt['span']
        assert source[span['start']['offset']:span['end']['offset']] == stmt['text']


def test_wrong_delimiter_reports_evidence_without_guessing():
    data = artifact('TEST A;\nMEASURE VOLTAGE;\nEND;\n')
    assert data['summary']['statement_count'] == 1
    assert data['summary']['terminated_count'] == 0
    assert data['coverage']['unconfigured_delimiter_tokens'] == {';': 3}
    assert data['coverage']['diagnostics_by_code']['PARSE_POSSIBLE_TERMINATOR_MISMATCH'] == 1
    correct = artifact('TEST A;\nMEASURE VOLTAGE;\nEND;\n', {'profile':'semicolon'})
    assert correct['summary']['statement_count'] == 3
    assert correct['summary']['operation_candidate_count'] == 1
    assert len(correct['graph']['edges']) == 3


def test_mixed_and_custom_tokens_and_quote_options():
    mixed = artifact('TEST A$\nMEASURE VOLTAGE;\nEND$', {'profile':'mixed'})
    assert mixed['coverage']['observed_delimiter_tokens'] == {'$': 2, ';': 1}
    assert mixed['summary']['terminated_count'] == 3
    custom = artifact(r'''TEST "a\"#b"#MEASURE 'x''#y'#END#''', {
        'profile': 'custom', 'terminators': ['#'], 'backslash_quote_escape': True,
    })
    assert custom['summary']['terminated_count'] == 3
    assert custom['coverage']['observed_delimiter_tokens'] == {'#': 3}
    assert custom['configuration']['lexer']['backslash_quote_escape'] is True
    assert custom['diagnostics'] == []


def test_malformed_group_recovery_and_strict_mode():
    source = (FIXTURES / 'malformed.as').read_text()
    for strict in (False, True):
        data = artifact(source, {'strict':strict})
        assert data['summary']['statement_count'] == 4
        assert data['summary']['terminated_count'] == 3
        assert data['summary']['operation_candidate_count'] == 2
        codes = {d['code']: d['severity'] for d in data['diagnostics']}
        assert codes == {code: ('error' if strict else 'warning') for code in (
            'PARSE_UNCLOSED_GROUP', 'PARSE_UNMATCHED_CLOSER', 'PARSE_UNTERMINATED_STATEMENT')}
        assert data['coverage']['incomplete_punctuation_groups'] == 1
        assert ''.join(s['text'] for s in data['statements']) + data['trailing_text'] == source


@pytest.mark.parametrize('payload', [
    [], {'profile': []}, {'profile': 'unknown'}, {'strict': 1}, {'line_comments': '//'},
    {'block_comments': [['/*']]}, {'block_comments': [['/*', 7]]},
    {'profile': 'custom'}, {'profile':'custom','terminators':[]},
    {'profile':'custom','terminators':['$','$']}, {'profile':'custom','terminators':['(']},
    {'profile':'custom','terminators':['END']}, {'profile':'custom','terminators':[';;']},
    {'profile':'dollar','terminators':[';']}, {'line_comments':['$']},
    {'line_comments':['\n']}, {'unknown_key': True}, {'backslash_quote_escape':'false'},
])
def test_invalid_config_rejected(payload):
    with pytest.raises(ValueError):
        analysis_config_from_dialect(payload)


def test_parser_rejects_inconsistent_lexeme_spans():
    lexed = lex_source('END$')
    malformed = replace(lexed, tokens=(replace(lexed.tokens[0], lexeme='EN'), *lexed.tokens[1:]))
    with pytest.raises(ValueError, match='contiguous'):
        parse_tokens(malformed)


def test_provider_configuration_is_local_and_graph_revision_bound(tmp_path):
    (tmp_path / 'same.as').write_text('TEST A;MEASURE VOLTAGE;END;')
    options = analysis_config_from_dialect({'profile':'semicolon'})
    default = build_navigation_snapshot('same.as', tmp_path, include_provider_artifact=True)
    selected = build_navigation_snapshot('same.as', tmp_path, include_provider_artifact=True, atlas_config=options)
    assert default['source_sha256'] == selected['source_sha256']
    assert atlas_graph_view(default)['source_revision'] != atlas_graph_view(selected)['source_revision']
    assert selected['provider_artifact']['summary']['terminated_count'] == 3
    assert default == build_navigation_snapshot('same.as', tmp_path, include_provider_artifact=True)
    (tmp_path / 'other.py').write_text('x=1')
    with pytest.raises(ValueError, match='only to ATLAS'):
        build_navigation_snapshot('other.py', tmp_path, atlas_config=options)


def test_corpus_reports_actual_configuration_and_structural_coverage(tmp_path):
    config = analysis_config_from_dialect({'profile':'semicolon','line_comments':['//'], 'block_comments':[['/*','*/']]})
    source = FIXTURES / 'semicolon.as'
    file = tmp_path / 'sample.as'
    file.write_bytes(source.read_bytes())
    single = validate_file(file, config=config)
    corpus = validate_corpus(tmp_path, config=config)
    assert single['configuration']['lexer']['line_comments'] == ['//']
    assert single['coverage']['terminated_statement_count'] == 4
    assert corpus['summary']['terminated_statement_count'] == 4
    assert corpus['files'][0]['coverage'] == single['coverage']
    assert not single['interpretation']['grammar_validated']
    assert all(f['source_evidence'] is None for f in single['grammar_register'])
