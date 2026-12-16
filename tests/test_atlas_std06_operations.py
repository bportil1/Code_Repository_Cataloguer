"""Authored partial envelopes; not certified programs or equipment tests."""
from code_analyzer.language_providers._atlas_engine import analyze_source, analysis_config_from_dialect, validate_source
from code_analyzer.language_providers._atlas_engine.operations_716_1989 import inspect_operations
from code_analyzer.language_providers._atlas_engine.control_716_1989 import inspect_control_grammar
from code_analyzer.language_providers._atlas_engine.grammar_716_1989 import inspect_outer_grammar
from code_analyzer.language_providers._atlas_engine.parser import parse_source

CONFIG = analysis_config_from_dialect({'profile':'ieee-716-1989'})


def source(*lines):
    return ''.join('        '+line+'\n' for line in lines)


def check(*lines):
    text = source(*lines)
    analysis = analyze_source(text, config=CONFIG)
    data = analysis.to_dict()
    result = data['standard_operation_evidence']
    assert analysis.parsed.to_source() == text
    assert result == validate_source(text, config=CONFIG)['standard_operation_evidence']
    assert not data['interpretation']['grammar_validated']
    for r in result['statements']:
        span = r['head_span']
        assert text[span['start']['offset']:span['end']['offset']].strip()
        for field in r['fields']:
            if field is not None:
                assert text[field['start']['offset']:field['end']['offset']].strip()
    return result, {d['code'] for d in data['diagnostics']}


def test_signal_timer_dispatch():
    r,c = check("READ, (TIME INTO 'T'), TIMER 'CLOCK'$", "READ, (VOLTAGE INTO 'V'), DC SIGNAL, CNX HI J1$",
                "RESET, TIMER ALL$", "RESET, DC SIGNAL, CNX HI J1$", "WAIT FOR, 1 SEC$",
                "ENABLE, EVENT 'E1', 'E2'$", "DISABLE, EVENT ALL$", "ENABLE, DIGITAL CONFIGURATION 'D'$")
    assert [s['operation'] for s in r['statements']] == ['read_timer','read','reset_timer','reset','wait_for','enable_event','disable_event']
    assert all(s['status']=='envelope_candidate_payload_pending' for s in r['statements'])
    assert 'IEEE1989_OPERATION_SHAPE' not in c


def test_signal_group_and_top_level_fields():
    r,c=check("MEASURE, (VOLTAGE INTO 'V', FREQ INTO 'F'), AC SIGNAL, CNX HI J1$", "APPLY, DC SIGNAL, VOLTAGE 2 V, CNX HI J1$", "REMOVE, ALL$")
    assert [len(s['fields']) for s in r['statements']]==[3,3,1]
    assert 'IEEE1989_OPERATION_SHAPE' not in c


def test_macro_not_timing_block():
    r,c=check("DO, EXCHANGE, 'X', WAIT, MAX-TIME 1 SEC$", "UPDATE, 'X', EXCHANGE$", "UPDATE, 'P', PROTOCOL, WHEN 'E'$")
    assert [s['operation'] for s in r['statements']]==['do_exchange','update_exchange','update_protocol']
    assert all(s['status']=='envelope_candidate_payload_pending' for s in r['statements'])
    assert not r['timing_blocks'] and 'IEEE1989_OPERATION_SHAPE' not in c


def test_timing_nesting_and_unit_boundaries():
    r,c=check("BEGIN, ATLAS PROGRAM$", "DO, SIMULTANEOUS$", "DO, TIMED DIGITAL, STIM-RATE 1 HZ$", "IF, 'X', THEN$", "STIMULATE, ONE, ON J1$", "END, IF$", "END, DO$", "END, DO$", "TERMINATE, ATLAS PROGRAM$")
    a,b=r['timing_blocks']
    assert a['kind']=='do_simultaneous' and b['kind']=='do_timed_digital'
    assert b['parent_block_id']==a['id']
    assert a['close_statement_id']=='stmt-000008' and b['close_statement_id']=='stmt-000007'
    assert r['statements'][0]['parent_block_id']=='block-stmt-000004'
    assert 'IEEE1989_UNMATCHED_CONTROL_END' not in c


def test_crossed_timing_control_and_unclosed_boundary():
    r,c=check("BEGIN, ATLAS PROGRAM$", "DO, SIMULTANEOUS$", "IF, 'X', THEN$", "END, DO$", "END, IF$", "TERMINATE, ATLAS PROGRAM$", "END, DO$")
    assert r['timing_blocks'][0]['close_statement_id'] is None
    assert {'IEEE1989_UNMATCHED_CONTROL_END','IEEE1989_UNCLOSED_CONTROL'} <= c


def test_malformed_and_no_false_quoted_group_matches():
    r,c=check("MEASURE, DC SIGNAL$", "READ, (TIME), TIMER 'T'$", "DISABLE, EVENT 'E', ALL$", "DO, EXCHANGE, 'X'$", "OUTPUT, 'RESET, TIMER ALL'$", "(READ, TIMER)$", "APPLY, DC SIGNAL, $", "REMOVE, ALL")
    assert len(r['statements'])==6
    assert all(s['status']=='invalid_operation_envelope' for s in r['statements'])
    assert 'IEEE1989_OPERATION_SHAPE' in c
    assert 'standard_operation_evidence' not in analyze_source('READ$').to_dict()


def test_large_flat_inventory():
    text=source(*['RESET, TIMER ALL$']*10000)
    parsed=parse_source(text, lexer_config=CONFIG.lexer, config=CONFIG.parser)
    outer,_=inspect_outer_grammar(parsed)
    control,_=inspect_control_grammar(parsed,outer)
    r,c=inspect_operations(parsed,control)
    assert len(r['statements'])==10000 and not c
