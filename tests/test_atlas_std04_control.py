from code_analyzer.language_providers._atlas_engine import (
    analyze_source, analysis_config_from_dialect, validate_source,
)
from code_analyzer.language_providers._atlas_engine.control_716_1989 import inspect_control_grammar
from code_analyzer.language_providers._atlas_engine.grammar_716_1989 import inspect_outer_grammar
from code_analyzer.language_providers._atlas_engine.parser import parse_source

CONFIG = analysis_config_from_dialect({'profile':'ieee-716-1989'})


def source(*lines):
    return ''.join('        '+line+'\n' for line in lines)


def check(*lines):
    text = source(*lines)
    result = analyze_source(text, config=CONFIG)
    assert result.parsed.to_source() == text
    data = result.to_dict()
    assert data['standard_control_grammar'] == validate_source(text, config=CONFIG)['standard_control_grammar']
    assert not data['interpretation']['grammar_validated']
    return data['standard_control_grammar'], {d['code'] for d in data['diagnostics']}


def test_nested_control_and_source_links():
    g, codes = check("BEGIN, ATLAS PROGRAM 'X'$", "DEFINE, 'P', GLOBAL, PROCEDURE$",
        "IF, 'X' EQ 1, THEN$", "WHILE, 'X' EQ 1, THEN$", "LEAVE, IF$", "END, WHILE$",
        "ELSE$", "LEAVE, 'P'$", "END, IF$", "END, 'P'$", "PERFORM, 'P'$", "FINISH$",
        "TERMINATE, ATLAS PROGRAM 'X'$")
    proc, cond, loop = g['blocks']
    assert [b['kind'] for b in g['blocks']] == ['procedure','if','while']
    assert all(b['status']=='paired_envelopes_body_pending' for b in g['blocks'])
    assert cond['parent_block_id']==proc['id'] and loop['parent_block_id']==cond['id']
    assert loop['parent_segment']=='then'
    assert cond['else_statement_id']=='stmt-000007'
    leaves = [r for r in g['statements'] if r.get('role')=='leave']
    assert leaves[0]['enclosing_candidate_block_id']==cond['id']
    assert leaves[1]['enclosing_candidate_block_id']==proc['id']
    assert leaves[1]['segment']=='else'
    assert proc['unit_open_statement_id']=='stmt-000001'
    assert not any(c.startswith('IEEE1989_') for c in codes)


def test_for_and_step_target_is_pending():
    g,c=check("FOR, 'I' = 1 THRU 3, THEN$", "LEAVE, FOR STEP 000001$", "END, FOR$")
    assert g['blocks'][0]['kind']=='for'
    assert g['statements'][1]['status']=='explicit_step_target_pending'
    assert 'enclosing_candidate_block_id' not in g['statements'][1]
    assert not any(x.startswith('IEEE1989_') for x in c)


def test_malformed_shape_and_recovery():
    g,c=check("IF, 'A', THEN$", "WHILE, 'A'$", "END, WHILE$", "ELSE$", "ELSE$", "END, IF$", "LEAVE, IF$")
    assert {'IEEE1989_CONTROL_SHAPE','IEEE1989_UNMATCHED_CONTROL_END','IEEE1989_UNMATCHED_ELSE','IEEE1989_EMPTY_CONTROL_SEGMENT','IEEE1989_LEAVE_TARGET_NOT_FOUND'} <= c
    assert g['blocks'][0]['status']=='paired_with_diagnostics'


def test_external_procedure_body_and_name():
    g,c=check("DEFINE, 'P', EXTERNAL, PROCEDURE$", "END, 'P'$", "DEFINE, 'Q', EXTERNAL, PROCEDURE$", "FINISH$", "END, 'R'$")
    assert g['blocks'][0]['external'] and g['blocks'][0]['status']=='paired_envelopes_body_pending'
    assert g['blocks'][1]['status']=='name_mismatch'
    assert {'IEEE1989_EXTERNAL_PROCEDURE_BODY','IEEE1989_PROCEDURE_NAME_MISMATCH'} <= c


def test_unit_boundaries_and_nested_procedures():
    g,c=check("BEGIN, ATLAS PROGRAM$", "DEFINE, 'P', PROCEDURE$", "DEFINE, 'Q', PROCEDURE$", "IF, 'A', THEN$", "TERMINATE, ATLAS PROGRAM$", "BEGIN, ATLAS MODULE 'M'$", "END, IF$", "TERMINATE, ATLAS MODULE 'M'$")
    assert {'IEEE1989_NESTED_PROCEDURE','IEEE1989_UNCLOSED_CONTROL','IEEE1989_UNMATCHED_CONTROL_END'} <= c
    assert all(b['close_statement_id'] is None for b in g['blocks'])


def test_quoted_keywords_and_other_define_are_not_controls():
    g,c=check("OUTPUT, 'IF, THEN'$", "DEFINE, 'A', SIGNAL$", "IF, 'A', THEN$", "OUTPUT, 'END, IF'$", "END, IF, 'MESSAGE'$")
    assert len(g['blocks'])==1
    assert g['statements'][0]['status']=='body_production_pending'
    assert g['statements'][1]['status']=='body_production_pending'
    assert 'standard_control_grammar' not in analyze_source('IF$').to_dict()


def test_deep_flat_control_records():
    depth=2000
    text=source(*(["IF, 'A', THEN$"]*depth+["FINISH$"]+["END, IF$"]*depth))
    parsed=parse_source(text, lexer_config=CONFIG.lexer, config=CONFIG.parser)
    outer,_=inspect_outer_grammar(parsed)
    g,c=inspect_control_grammar(parsed,outer)
    assert len(g['blocks'])==depth and not c
    assert all(b['close_statement_id'] for b in g['blocks'])


def test_procedure_groups_are_opaque_and_commentary_is_not_body():
    text = source("DEFINE, 'P', EXTERNAL, PROCEDURE ('A' IS INTEGER) RESULT ('B' IS INTEGER)$") + "C not a procedure body $\n" + source("END, 'P'$")
    data = analyze_source(text, config=CONFIG).to_dict()
    assert data['standard_control_grammar']['blocks'][0]['status']=='paired_envelopes_body_pending'
    assert 'IEEE1989_EXTERNAL_PROCEDURE_BODY' not in {d['code'] for d in data['diagnostics']}


def test_entry_flag_inside_procedure():
    text=source("DEFINE, 'P', PROCEDURE$") + 'E000010 FINISH$\n' + source("END, 'P'$")
    data=analyze_source(text,config=CONFIG).to_dict()
    assert 'IEEE1989_PROCEDURE_ENTRY_FLAG' in {d['code'] for d in data['diagnostics']}
    assert data['standard_control_grammar']['blocks'][0]['status']=='paired_with_diagnostics'
