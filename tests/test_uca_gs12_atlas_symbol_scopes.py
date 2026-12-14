"""Explicit structural conventions; synthetic sources are not certified ATLAS grammar."""
from pathlib import Path
import pytest

from code_analyzer.language_providers._atlas_engine import analyze_source, analysis_config_from_dialect, validate_source
from code_analyzer.group_analysis import analyze_source_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex
from code_analyzer.source_analysis import atlas_syntax_response

FIXTURE = Path(__file__).parent / 'fixtures' / 'atlas' / 'scope_candidates.as'

def config(**symbol_options):
    return analysis_config_from_dialect({'block_rules': [{'opener':'PROCEDURE', 'closer':'END PROCEDURE'},
                                                       {'opener':'BEGIN','closer':'END'}],
        'symbols': {'profile':'illustrative', 'scope_policy':'nearest_candidate', **symbol_options}})


def analyze(text, **options):
    return analyze_source(text, config=config(**options)).to_dict()


def test_explicit_profile_and_scopes_preserve_real_spans_and_candidates():
    text = FIXTURE.read_text(); a = analyze(text)
    scopes = {s['id']:s for s in a['scopes']}
    assert set(scopes) == {'file-scope','block-000002','block-000010'}
    assert scopes['block-000002']['parent_id'] == 'file-scope'
    assert scopes['block-000002']['closer_statement_id'] == 'stmt-000009'
    assert scopes['block-000010']['status'] == 'paired'
    symbols = a['symbols']; refs = a['references']
    assert [(s['kind'], s['name']) for s in symbols] == [('variable','shared'),('procedure','alpha'),('variable','shared'),('resource','meter'),('label','100'),('procedure','beta'),('test','trial')]
    assert symbols[1]['scope_id'] == 'file-scope' and symbols[1]['body_scope_id'] == 'block-000002'
    assert symbols[2]['scope_id'] == 'block-000002'
    assert symbols[4]['recognition'].endswith('numeric_label_candidate')
    assert [r['name'] for r in refs] == ['meter','100','external_task','shared','alpha','trial']
    for r,s in zip(refs, [symbols[3],symbols[4],None,symbols[0],symbols[1],symbols[6]]):
        assert r['target_symbol_ids'] == ([s['symbol_id']] if s else [])
        assert r['semantic_status'] == 'unverified'
    assert refs[2]['kind_hint'] == 'procedure' and refs[2]['resolution'] == 'unresolved'
    assert refs[3]['file_candidate_ids'] == [symbols[0]['symbol_id'],symbols[2]['symbol_id']]
    for record in symbols+refs:
        span = record['span']; assert text[span['start']['offset']:span['end']['offset']] == record['name']
        intro = record.get('declaration_head_span') or record.get('introducer_span')
        if intro:
            assert ' '.join(text[intro['start']['offset']:intro['end']['offset']].split()) == (record.get('declaration_head') or record['introducer'])
    assert a['summary']['semantic_verified_count'] == 0
    assert all(e['execution_semantics']=='unknown' for e in a['graph']['edges'])
    assert not a['diagnostics']


def test_nested_shadowing_nearest_scope_vs_filewide_and_ambiguity():
    text = 'DECLARE x$BEGIN$DECLARE x$MEASURE x$BEGIN$MEASURE x$DECLARE x$DECLARE x$MEASURE x$END$MEASURE x$END$MEASURE x$'
    a = analyze(text); syms = a['symbols']; refs = a['references']
    # Deliberately includes declarations after a reference; no source-order visibility claim.
    assert [r['target_symbol_ids'] for r in refs] == [[syms[1]['symbol_id']], [syms[2]['symbol_id'],syms[3]['symbol_id']], [syms[2]['symbol_id'],syms[3]['symbol_id']], [syms[1]['symbol_id']], [syms[0]['symbol_id']]]
    assert [r['resolution'] for r in refs] == ['unique_candidate','ambiguous','ambiguous','unique_candidate','unique_candidate']
    assert sum(d['code']=='SYMBOL_DUPLICATE_CANDIDATES' for d in a['diagnostics'])==1
    edges = [e for e in a['graph']['edges'] if e['relationship']=='candidate_unique_name_match']
    assert len(edges)==3
    wide = analyze(text, scope_policy='file')
    assert all(r['resolution']=='ambiguous' for r in wide['references'])
    assert all(len(r['target_symbol_ids'])==4 for r in wide['references'])


def test_kind_case_and_unresolved_cross_scope_evidence():
    a = analyze('PROCEDURE p$DECLARE RESOURCE meter$END PROCEDURE$CALL p$MEASURE USING METER$', case_sensitive=False)
    assert a['references'][1]['resolution']=='unresolved'
    assert a['references'][1]['file_candidate_ids']==[a['symbols'][1]['symbol_id']]
    b = analyze('PROCEDURE p$END PROCEDURE$DECLARE p$CALL P$', case_sensitive=False)
    assert b['references'][0]['target_symbol_ids']==[b['symbols'][0]['symbol_id']]
    c = analyze('PROCEDURE p$END PROCEDURE$CALL P$', case_sensitive=True)
    assert c['references'][0]['resolution']=='unresolved'
    assert c['references'][0]['normalized_name']=='P'


def test_custom_longest_phrases_and_names_not_in_comments_or_literals():
    text='DEFINE PROCEDURE, foo$// CALL ignored$\nPRINT "CALL fake"$DO CALL, foo$DO CALL absent$DEFINE x$'
    opts={'line_comments':['//'], 'symbols': {'declaration_heads':[{'kind':'variable','head':'DEFINE'}, {'kind':'procedure','head':'DEFINE PROCEDURE'}],
          'reference_introducers':[{'kind':'procedure','head':'DO CALL'}], 'lexical_name_matches':False}}
    a=analyze_source(text, config=analysis_config_from_dialect(opts)).to_dict()
    assert [(s['kind'],s['name']) for s in a['symbols']]==[('procedure','foo'),('variable','x')]
    assert [(r['name'],r['resolution']) for r in a['references']]==[('foo','unique_candidate'),('absent','unresolved')]
    assert all(r['introducer']=='DO CALL' for r in a['references'])


def test_defaults_and_explicit_empty_rule_override():
    text='DECLARE x$CALL x$MEASURE USING meter$'
    default=analyze_source(text).to_dict()
    assert not default['symbols'] and len(default['references'])==1 # legacy resource hint
    assert default['references'][0]['recognition']=='operation_resource_hint'
    disabled=analyze(text, declaration_heads=[], reference_introducers=[], resource_hints=False)
    assert not disabled['symbols'] and not disabled['references']
    assert disabled['summary']['candidate_scope_count']==1


def test_unclosed_scope_and_missing_names_preserve_diagnostics():
    opts={'strict':True,'symbols':{'profile':'illustrative','scope_policy':'nearest_candidate'}}
    c=analysis_config_from_dialect(opts)
    source='BEGIN$DECLARE$CALL$LABEL 123$GOTO 123$'
    a=analyze_source(source,config=c).to_dict()
    assert a['scopes'][1]['status']=='unclosed'
    codes={d['code']:d['severity'] for d in a['diagnostics']}
    assert codes=={'HIERARCHY_UNCLOSED_BLOCK':'error','SYMBOL_MISSING_IDENTIFIER':'error','REFERENCE_MISSING_NAME':'error'}
    assert len(a['symbols'])==len(a['references'])==1
    v=validate_source(source,config=c)
    assert v['symbol_index_summary']=={'candidate_scope_count':2,'symbol_candidate_count':1,'reference_candidate_count':1}
    assert v['configuration']['symbols']==a['configuration']['symbols']
    assert {d['code'] for d in v['diagnostics']}==set(codes)


@pytest.mark.parametrize('symbols',[None, [], {'unknown':True}, {'profile':'invalid'}, {'scope_policy':'automatic'}, {'case_sensitive':'true'}, {'declaration_heads':[{'kind':'bad','head':'X'}]}, {'declaration_heads':[{'kind':'variable','head':'X, Y'}]}, {'reference_introducers':[{'kind':'procedure','head':'GO TO'}, {'kind':'label','head':' go  to '}]}, {'declaration_heads':[{'kind':'variable','head':'DECLARE X'}], 'reference_introducers':[{'kind':'variable','head':'declare x'}]}])
def test_invalid_symbol_options_rejected(symbols):
    with pytest.raises(ValueError): analysis_config_from_dialect({'symbols':symbols})


def test_file_group_graph_and_persistent_scope_evidence(tmp_path):
    (tmp_path/'a.as').write_text('PROCEDURE alpha$END PROCEDURE$')
    (tmp_path/'b.as').write_text('PROCEDURE beta$CALL alpha$END PROCEDURE$')
    dialect={'symbols':{'profile':'illustrative','scope_policy':'nearest_candidate'},'block_rules':[{'opener':'PROCEDURE','closer':'END PROCEDURE'}]}
    c=analysis_config_from_dialect(dialect)
    single=atlas_syntax_response('b.as',tmp_path,c)
    assert single['snapshot']['provider_artifact']['references'][0]['resolution']=='unresolved'
    manifest=resolve_source_scope(tmp_path,{'mode':'repository','language':'atlas'})
    req={'scope':manifest['scope'],'selection_id':manifest['selection_id'],'dialect':dialect}
    group=analyze_source_group(tmp_path,req)
    assert group['complete'] and group['cross_file_resolution']
    assert group['cross_file_candidates']['summary']['unique_candidate'] == 1
    assert group['files'][1]['analysis']==single
    assert all(not e['traceable'] for e in group['graphs']['graph_view']['graph_view']['edges'])
    index=SourceIndex(tmp_path);index.record_group(group)
    rev=group['analysis_revision']
    ref=index.lookup_group(rev,lens='graph_view',kind='reference_candidate')['items'][0]['evidence']
    assert ref['candidate_detail']['normalized_name']=='alpha'
    assert ref['candidate_detail']['scope_id']=='block-000001'
    assert ref['scope_record']['id']=='block-000001' and ref['scope_record']['status']=='paired'
    sym=index.lookup_group(rev,lens='graph_view',kind='symbol_candidate',text='alpha')['items'][0]['evidence']
    assert sym['scope_record']['id']=='file-scope' and sym['body_scope_record']['id']=='block-000001'
    changed=analyze_source_group(tmp_path,{**req,'dialect':{'symbols':{'profile':'illustrative'}}})
    assert changed['analysis_revision'] != rev


def test_many_candidate_declarations_and_references_without_truncation():
    n=5101
    source=''.join(f'DECLARE v{i}$MEASURE v{i}$' for i in range(n))
    result=analyze_source(source,config=config())
    assert len(result.indexed.symbols)==len(result.indexed.references)==len(result.indexed.relationships)==n
    assert all(r.resolution=='unique_candidate' for r in result.indexed.references)
    assert result.indexed.references[-1].target_symbol_ids==(result.indexed.symbols[-1].symbol_id,)
