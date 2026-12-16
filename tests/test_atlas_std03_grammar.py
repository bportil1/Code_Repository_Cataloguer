from code_analyzer.language_providers._atlas_engine import analyze_source, validate_source, analysis_config_from_dialect

CONFIG = analysis_config_from_dialect({'profile':'ieee-716-1989'})

def check(*lines):
    source = ''.join('        '+line+'\n' for line in lines)
    result = analyze_source(source, config=CONFIG)
    assert result.parsed.to_source() == source
    data = result.to_dict()
    validated = validate_source(source, config=CONFIG)
    assert data['standard_outer_grammar'] == validated['standard_outer_grammar']
    assert not data['interpretation']['grammar_validated']
    return data['standard_outer_grammar'], {d['code'] for d in data['diagnostics']}

def test_program_and_module():
    g,c = check("BEGIN, ATLAS PROGRAM 'A'$", 'FINISH$', "TERMINATE, ATLAS PROGRAM 'A'$", "BEGIN, ATLAS MODULE 'B'$", "TERMINATE, ATLAS MODULE 'B'$")
    assert [u['status'] for u in g['units']] == ['paired_boundaries_body_pending']*2
    assert g['units'][0]['body_statement_ids'] == ['stmt-000002']
    assert not any(x.startswith('IEEE1989_') for x in c)

def test_invalid_and_mismatch():
    g,c = check("BEGIN, ATLAS MODULE$", "BEGIN, ATLAS MODULE 'A'$", "TERMINATE, ATLAS PROGRAM$", "TERMINATE, ATLAS MODULE 'B'$")
    assert {'IEEE1989_BOUNDARY_SHAPE','IEEE1989_UNIT_KIND_MISMATCH','IEEE1989_UNIT_NAME_MISMATCH'} <= c
    assert g['units'][0]['status']=='name_mismatch'

def test_nesting_duplicate_orphan():
    g,c=check("TERMINATE, ATLAS MODULE 'A'$", "BEGIN, ATLAS MODULE 'A'$", "BEGIN, ATLAS MODULE 'A'$", "TERMINATE, ATLAS MODULE 'A'$")
    assert {'IEEE1989_ORPHAN_TERMINATOR','IEEE1989_NESTED_UNIT','IEEE1989_UNCLOSED_UNIT','IEEE1989_DUPLICATE_MODULE'} <= c
    assert len(g['units'])==2

def test_generic_and_fragments():
    assert 'standard_outer_grammar' not in analyze_source('BEGIN$').to_dict()
    g,c=check('FINISH$')
    assert not g['units'] and g['statements'][0]['status']=='body_production_pending'

def test_malformed_body_not_validated():
    g,c=check('BEGIN, ATLAS PROGRAM$', 'UNKNOWN WORD$', 'TERMINATE, ATLAS PROGRAM$')
    assert g['statements'][1]['status']=='body_production_pending'
    assert g['units'][0]['status']=='paired_boundaries_body_pending'
