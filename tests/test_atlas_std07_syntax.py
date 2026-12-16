"""Partial standard tree projection: evidence, navigation and recovery."""
import random
from code_analyzer.language_providers._atlas_engine import (
    analyze_source, analysis_config_from_dialect, validate_source,
)
from code_analyzer.syntax_tree_presentation import syntax_analysis_views
from code_analyzer.source_analysis import atlas_syntax_response

CONFIG = analysis_config_from_dialect({'profile': 'ieee-716-1989'})


def source(*lines):
    return ''.join('        '+line+'\n' for line in lines)


def inspect(text):
    result = analyze_source(text, config=CONFIG)
    artifact = result.to_dict()
    tree = artifact['structural_ast']
    assert result.parsed.to_source() == text
    assert tree == result.hierarchy.to_dict()
    assert tree['basis'].startswith('ieee716_1989_partial')
    assert not tree['summary']['grammar_validated']
    views = syntax_analysis_views(tree, relative_path='fixture.as', source_revision='test')
    assert [n['id'] for n in views['source_sequence_view']['nodes']] == [s['id'] for s in artifact['statements']]
    lexical = result.syntax_hierarchy.to_dict()
    before = {n['id']: n for n in lexical['nodes']}
    after = {n['id']: n for n in tree['nodes']}
    assert before.keys() <= after.keys()
    for ident, n in before.items():
        assert n['span'] == after[ident]['span']
        if n['kind'] != 'statement':
            assert n == after[ident]
    assert validate_source(text, config=CONFIG)['structural_ast_summary'] == tree['summary']
    return artifact, after


def test_containment_and_classifications():
    text = source("BEGIN, ATLAS PROGRAM$", "DEFINE, 'P', PROCEDURE$", "DECLARE, VARIABLE, 'X' IS INTEGER$",
                  "IF, 'X', THEN$", "DO, SIMULTANEOUS$", "RESET, TIMER ALL$", "END, DO$",
                  "ELSE$", "UNKNOWN, 'PAYLOAD'$", "END, IF$", "END, 'P'$", "TERMINATE, ATLAS PROGRAM$")
    a, n = inspect(text)
    assert n['block-stmt-000002']['parent_id'] == 'unit-stmt-000001'
    assert n['block-stmt-000004']['parent_id'] == 'block-stmt-000002'
    assert n['block-stmt-000005']['parent_id'] == 'block-stmt-000004'
    assert n['stmt-000003']['standard_evidence']['declaration']['kind'] == 'variable'
    assert n['stmt-000002']['standard_evidence']['procedure_symbol_ids']
    assert n['stmt-000006']['standard_evidence']['operation']['operation'] == 'reset_timer'
    assert n['stmt-000009']['control_segment'] == 'else'
    assert n['stmt-000009']['status'] == 'payload_grammar_pending'
    assert n['stmt-000010']['parent_id'] == 'block-stmt-000004'
    assert n['stmt-000012']['parent_id'] == 'unit-stmt-000001'
    assert a['structural_ast']['summary']['standard_envelope_count'] == 4


def test_unclosed_members_recovered_without_invented_closers():
    _, n = inspect(source('BEGIN, ATLAS PROGRAM$', "IF, 'X', THEN$", 'RESET, TIMER ALL$', 'END, WHILE$'))
    for key in ('unit-stmt-000001', 'block-stmt-000002'):
        assert n[key]['status'] == 'unclosed'
        assert n[key]['closer_statement_id'] is None
        assert n[key]['span']['end'] == n['stmt-000004']['span']['end']
    assert n['stmt-000004']['status'] == 'invalid_control_placement'


def test_malformed_recovery_and_separate_units():
    a, n = inspect(source('BEGIN, ATLAS PROGRAM$', "IF, 'X', THEN$", "BEGIN, ATLAS MODULE 'M'$", 'ELSE$', "TERMINATE, ATLAS MODULE 'M'$", 'END, IF$'))
    assert n['unit-stmt-000001']['span']['end'] == n['stmt-000002']['span']['end']
    assert n['unit-stmt-000003']['parent_id'] is None
    assert n['stmt-000006']['parent_id'] is None
    assert a['structural_ast']['summary']['standard_envelope_count'] == 3


def test_navigation_existing_graph_interface(tmp_path):
    text = source('BEGIN, ATLAS PROGRAM$', 'RESET, TIMER ALL$', 'TERMINATE, ATLAS PROGRAM$')
    (tmp_path/'demo.as').write_text(text)
    response = atlas_syntax_response('demo.as', tmp_path, CONFIG)
    assert response['source_view']['text'] == text
    assert 'unit-stmt-000001' in {n['id'] for n in response['ast_graph_view']['nodes']}
    assert len(response['source_sequence_view']['nodes']) == 3
    assert response['ast_graph_view']['source_revision'] == response['graph_view']['source_revision']


def test_deep_projection_iterative():
    depth = 2000
    text = source(*(["IF, 'X', THEN$"]*depth + ['RESET, TIMER ALL$'] + ['END, IF$']*depth))
    result = analyze_source(text, config=CONFIG)
    tree = result.hierarchy.to_dict()
    assert tree['summary']['standard_envelope_count'] == depth
    views = syntax_analysis_views(tree, relative_path='deep.as', source_revision='test')
    assert len(views['source_sequence_view']['nodes']) == depth*2+1


def test_recovery_combinations():
    rng = random.Random(716)
    heads = ['BEGIN, ATLAS PROGRAM$', 'TERMINATE, ATLAS PROGRAM$', "IF, 'X', THEN$", 'ELSE$',
             'END, IF$', 'END, WHILE$', "BEGIN, ATLAS MODULE 'M'$", "TERMINATE, ATLAS MODULE 'M'$",
             'RESET, TIMER ALL$', 'DO, SIMULTANEOUS$', 'END, DO$', 'UNRECOGNIZED$', 'BEGIN$']
    for _ in range(20):
        text = source(*rng.choices(heads, k=25))
        tree = analyze_source(text, config=CONFIG).hierarchy.to_dict()
        syntax_analysis_views(tree, relative_path='recovery.as', source_revision='test')


def test_generic_unchanged():
    data = analyze_source('BEGIN X$END$').to_dict()
    assert data['structural_ast']['basis'] == 'lexical_structure_and_configured_block_candidates'
    assert 'standard_envelope_count' not in data['structural_ast']['summary']
