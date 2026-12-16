"""Authored examples for limited IEEE declaration evidence (not full programs)."""
from code_analyzer.language_providers._atlas_engine import analyze_source, analysis_config_from_dialect, validate_source
from code_analyzer.language_providers._atlas_engine.symbols_716_1989 import inspect_declarations
from code_analyzer.language_providers._atlas_engine.control_716_1989 import inspect_control_grammar
from code_analyzer.language_providers._atlas_engine.grammar_716_1989 import inspect_outer_grammar
from code_analyzer.language_providers._atlas_engine.parser import parse_source

CONFIG = analysis_config_from_dialect({'profile':'ieee-716-1989'})


def source(*lines):
    return ''.join('        '+x+'\n' for x in lines)


def check(*lines):
    text = source(*lines)
    analysis = analyze_source(text, config=CONFIG)
    assert analysis.parsed.to_source() == text
    data = analysis.to_dict()
    result = data['standard_symbol_evidence']
    assert result == validate_source(text, config=CONFIG)['standard_symbol_evidence']
    assert not data['interpretation']['grammar_validated']
    for symbol in result['symbols']:
        span = symbol['label_span']
        assert text[span['start']['offset']:span['end']['offset']].startswith("'")
    return result, {d['code'] for d in data['diagnostics']}


def test_declaration_forms_and_group_semicolons():
    result,codes = check("DECLARE, CONSTANT, 'K' IS 1; 'L' IS 2$",
        "DECLARE, TYPE, 'T' IS INTEGER; 'R' IS RECORD OF ['A' IS INTEGER; 'B' IS BIT]$",
        "DECLARE, VARIABLE, 'X', 'Y' IS 'T'; 'Z' IS ARRAY (1 THRU 3) OF INTEGER$")
    assert [s['kind'] for s in result['symbols']] == ['constant','constant','type','type','variable','variable','variable']
    assert result['references'][0]['status']=='visible_type_candidate'
    assert result['references'][0]['target_symbol_ids']==[result['symbols'][2]['id']]
    assert not codes.intersection({'IEEE1989_DECLARATION_SHAPE','IEEE1989_DECLARATION_CLAUSE'})


def test_scope_shadowing_and_source_order():
    r,c=check("BEGIN, ATLAS PROGRAM$", "DECLARE, TYPE, 'T' IS INTEGER$",
        "DEFINE, 'P', PROCEDURE$", "DECLARE, VARIABLE, 'A' IS 'T'$",
        "DECLARE, TYPE, 'T' IS BIT$", "DECLARE, VARIABLE, 'B' IS 'T'$",
        "FINISH$", "END, 'P'$", "DEFINE, 'Q', PROCEDURE$", "DECLARE, VARIABLE, 'C' IS 'T'$",
        "FINISH$", "END, 'Q'$", "PERFORM, 'P'$", "TERMINATE, ATLAS PROGRAM$")
    types=[s for s in r['symbols'] if s['kind']=='type']
    assert [x['target_symbol_ids'] for x in r['references']]==[[types[0]['id']],[types[1]['id']],[types[0]['id']]]
    assert 'IEEE1989_DUPLICATE_DECLARATION' not in c


def test_global_external_no_implicit_visibility():
    r,c=check("BEGIN, ATLAS PROGRAM$", "DECLARE, GLOBAL, TYPE, 'T' IS INTEGER$", "FINISH$", "TERMINATE, ATLAS PROGRAM$",
        "BEGIN, ATLAS MODULE 'M'$", "DECLARE, VARIABLE, 'BEFORE' IS 'T'$", "DECLARE, EXTERNAL, TYPE, 'T' IS INTEGER$",
        "DECLARE, VARIABLE, 'AFTER' IS 'T'$", "TERMINATE, ATLAS MODULE 'M'$")
    assert [x['status'] for x in r['references']]==['unresolved_in_visible_prefix','visible_type_candidate']
    assert r['external_links'][0]['global_candidate_ids']==[r['symbols'][0]['id']]
    assert r['external_links'][0]['status']=='identity_candidate_type_check_pending'


def test_identity_and_case_and_global_duplicates():
    r,c=check("BEGIN, ATLAS PROGRAM$", "DECLARE, GLOBAL, VARIABLE, 'ABCDEFGHIJKLMNOP-X' IS INTEGER$",
        "DECLARE, VARIABLE, 'A BCDEFGHIJKLMNOP-Y' IS INTEGER; 'abcdefghijklmnop-X' IS INTEGER$",
        "FINISH$", "TERMINATE, ATLAS PROGRAM$", "BEGIN, ATLAS MODULE 'M'$",
        "DECLARE, GLOBAL, VARIABLE, 'ABCDEFGHIJKLMNOP-Z' IS INTEGER$", "TERMINATE, ATLAS MODULE 'M'$")
    assert [x['status'] for x in r['symbols']]==['declaration_candidate','duplicate_in_scope','declaration_candidate','declaration_candidate']
    assert {'IEEE1989_DUPLICATE_DECLARATION','IEEE1989_DUPLICATE_GLOBAL_DECLARATION'} <= c


def test_invalid_local_attributes_order_and_control_placement():
    r,c=check("DEFINE, 'P', PROCEDURE$", "DECLARE, GLOBAL, TYPE, 'T' IS INTEGER$", "FINISH$",
        "DECLARE, VARIABLE, 'X' IS INTEGER$", "IF, 'A', THEN$", "DECLARE, VARIABLE, 'Y' IS BIT$", "END, IF$", "END, 'P'$",
        "DECLARE, EXTERNAL, VARIABLE, 'Z' IS INTEGER INITIAL 1$")
    assert {'IEEE1989_DECLARATION_LOCAL_ATTRIBUTE','IEEE1989_DECLARATION_LOCAL_ORDER','IEEE1989_DECLARATION_CONTROL_PLACEMENT','IEEE1989_EXTERNAL_INITIAL'} <= c
    assert all(s['status']=='invalid_placement_or_envelope' for s in r['symbols'] if s['kind']!='procedure')


def test_malformed_recovery_and_unresolved_forward_reference():
    r,c=check("DECLARE, VARIABLE, 'A' IS 'T'$", "DECLARE, VARIABLE, 'B' IS; 'C' IS INTEGER$", "DECLARE, TYPE, 'T' IS INTEGER$", "DECLARE, VARIABLE, 'D' IS 'T'$", "DECLARE, VARIABLE, ' ' IS INTEGER$", "OUTPUT, 'DECLARE, VARIABLE, X'$")
    assert [x['status'] for x in r['references']]==['unresolved_in_visible_prefix','visible_type_candidate']
    assert {'IEEE1989_DECLARATION_CLAUSE','IEEE1989_DECLARATION_LABEL'} <= c
    assert len(r['declarations'])==5
    assert 'standard_symbol_evidence' not in analyze_source('DECLARE$').to_dict()


def test_large_declaration_inventory():
    text=source(*[f"DECLARE, VARIABLE, 'V{i}' IS INTEGER$" for i in range(10000)])
    parsed=parse_source(text, lexer_config=CONFIG.lexer, config=CONFIG.parser)
    outer,_=inspect_outer_grammar(parsed)
    control,_=inspect_control_grammar(parsed,outer)
    result,diagnostics=inspect_declarations(parsed,outer,control)
    assert len(result['symbols'])==10000 and not diagnostics


def test_ambiguous_and_non_type_references():
    r,c=check("DECLARE, TYPE, 'T' IS INTEGER$", "DECLARE, TYPE, 'T' IS BIT$", "DECLARE, VARIABLE, 'X' IS 'T'$", "DECLARE, CONSTANT, 'K' IS 1$", "DECLARE, VARIABLE, 'Y' IS 'K'$", "DECLARE, VARIABLE, 'Z' IS INTEGER INITIAL 'K'$")
    assert [x['status'] for x in r['references']]==['ambiguous','visible_non_type']
    assert len(r['references'][0]['target_symbol_ids'])==2
    assert 'IEEE1989_DUPLICATE_DECLARATION' in c
