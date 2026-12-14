"""Explicit candidate ATLAS flow; no dialect or runtime claims."""
from copy import deepcopy
import pytest
from code_analyzer.source_analysis import atlas_syntax_response
from code_analyzer.language_providers._atlas_engine.dialect import analysis_config_from_dialect
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.source_index import SourceIndex

DIALECT = {
    'block_rules': [{'opener': a, 'closer': b} for a,b in [('BEGIN','END'),('IF','END IF'),('WHILE','END WHILE'),('PROCEDURE','END PROCEDURE')]],
    'symbols': {'profile': 'illustrative'},
    'control_flow': {
        'blocks': [{'head': h, 'role': r} for h,r in [('BEGIN','sequence'),('IF','condition'),('WHILE','loop'),('PROCEDURE','region')]],
        'statements': [{'head': h, 'role': r} for h,r in [('APPLY','fallthrough'),('RETURN','return'),('BREAK','break'),('CONTINUE','continue'),('GO TO','jump'),('GOTO','jump'),('LABEL','label')]],
    },
}


def analyze(tmp_path, source, dialect=DIALECT):
    (tmp_path/'a.as').write_text(source, encoding='utf8')
    return atlas_syntax_response('a.as',tmp_path,analysis_config_from_dialect(dialect))


def flow(response):
    return response['snapshot']['provider_artifact']['control_flow']


def sid(i): return f'atlasflow:stmt:stmt-{i:06d}'


def outgoing(model,i):
    return [(e['kind'],e['target']) for e in model['edges'] if e['source']==sid(i)]


def test_explicit_opt_in_and_revisions(tmp_path):
    text='APPLY X$'
    plain=analyze(tmp_path,text,{})
    assert 'control_flow_view' not in plain
    result=analyze(tmp_path,text)
    model=flow(result)
    assert model['analysis_kind']=='candidate' and model['coverage']=='partial'
    assert model['source_revision']==result['ast_graph_view']['source_revision']
    assert model['analysis_revision']==result['control_flow_view']['source_revision']
    assert all(e['certainty']=='candidate' for e in model['edges'])
    assert all(not e['traceable'] and e['presentation']['dashed'] for e in result['control_flow_view']['edges'])
    assert result==analyze(tmp_path,text)
    assert plain['snapshot']['source_sha256']==result['snapshot']['source_sha256']
    changed=deepcopy(DIALECT);changed['control_flow']['statements']=[]
    assert flow(analyze(tmp_path,text,changed))['analysis_revision']!=model['analysis_revision']


def test_nested_if_else_and_loop_transfer(tmp_path):
    model=flow(analyze(tmp_path,'BEGIN$WHILE X$IF Y$CONTINUE$ELSE$BREAK$END IF$APPLY X$END WHILE$APPLY Z$END$'))
    assert set(outgoing(model,2))=={('true',sid(3)),('false',sid(10))}
    assert set(outgoing(model,3))=={('true',sid(4)),('false',sid(5))}
    assert outgoing(model,4)==[('continue',sid(2))]
    assert outgoing(model,5)==[('fallthrough',sid(6))]
    assert outgoing(model,6)==[('break',sid(10))]
    assert outgoing(model,7)==[('fallthrough',sid(8))]
    assert outgoing(model,9)==[('loop_back',sid(2))]
    assert outgoing(model,10)==[('fallthrough',sid(11))]


def test_nested_loop_context_and_empty_branch(tmp_path):
    model=flow(analyze(tmp_path,'WHILE X$WHILE Y$BREAK$END WHILE$CONTINUE$END WHILE$IF Z$ELSE$END IF$'))
    assert outgoing(model,3)==[('break',sid(5))]
    assert outgoing(model,5)==[('continue',sid(1))]
    assert set(outgoing(model,7))=={('true',sid(9)),('false',sid(8))}
    assert outgoing(model,8)==[('fallthrough',sid(9))]


def test_regions_and_unknown_calls(tmp_path):
    model=flow(analyze(tmp_path,'PROCEDURE A$RETURN$END PROCEDURE$CALL A$APPLY X$RETURN$'))
    assert len(model['regions'])==2
    file,proc=model['regions']
    assert outgoing(model,1)==[('fallthrough',sid(4))]
    assert outgoing(model,2)==[('return',proc['exit_id'])]
    assert outgoing(model,4)[0][0]=='unresolved'
    assert outgoing(model,6)[0][0]=='unresolved'
    nodes={n['id']:n for n in model['nodes']}
    assert all(nodes[e['source']]['region_id']==nodes[e['target']]['region_id'] for e in model['edges'])
    assert file['exit_id']!=proc['exit_id']


@pytest.mark.parametrize('source', ['IF X$APPLY X$', 'IF X$ELSE$ELSE$END IF$', 'IF X$ELSE X$END IF$', 'BEGIN$ELSE$END$', 'END$', 'APPLY (X$', 'APPLY X', 'BREAK$', 'CONTINUE 2$'])
def test_malformed_or_unsupported_stops_at_boundary(tmp_path,source):
    model=flow(analyze(tmp_path,source))
    assert outgoing(model,1)[0][0]=='unresolved'
    assert len(outgoing(model,1))==1


def test_ambiguous_label_candidates_and_numeric_labels(tmp_path):
    model=flow(analyze(tmp_path,'GOTO A$LABEL A$LABEL A$GO TO 100$LABEL 100$GOTO MISSING$'))
    assert set(outgoing(model,1))=={('jump',sid(2)),('jump',sid(3))}
    assert outgoing(model,4)==[('jump',sid(5))]
    assert outgoing(model,6)[0][0]=='unresolved'
    assert all(e['syntax_ids'] and len(e['syntax_ids'])==2 for e in model['edges'] if e['kind']=='jump')


def test_cross_suite_region_or_indirect_jumps_do_not_connect(tmp_path):
    model=flow(analyze(tmp_path,'GOTO L$PROCEDURE A$LABEL L$END PROCEDURE$IF X$GOTO M$ELSE$LABEL M$END IF$GOTO (L)$GOTO L + X$'))
    for i in (1,6,10,11):
        assert outgoing(model,i)[0][0]=='unresolved'
    assert not any(e['kind']=='jump' for e in model['edges'])


def test_explicit_head_and_comments(tmp_path):
    dialect=deepcopy(DIALECT);dialect['line_comments']=['//']
    model=flow(analyze(tmp_path,'// GOTO A\nAPPLY "GOTO A"$GOTO A$LABEL A$',dialect))
    assert outgoing(model,1)==[('fallthrough',sid(2))]
    assert outgoing(model,2)==[('jump',sid(3))]


@pytest.mark.parametrize('rules',[{'unknown':True},{'blocks':[{'head':'NOPE','role':'loop'}]}, {'statements':[{'head':'IF','role':'return'}]}, {'statements':[{'head':'GOTO','role':'unknown'}]}, {'statements':[{'head':'GOTO','role':'jump'},{'head':'goto','role':'jump'}]}, {'else_head':None}])
def test_invalid_rules_rejected(rules):
    dialect=deepcopy(DIALECT);dialect['control_flow']=rules
    with pytest.raises(ValueError):analysis_config_from_dialect(dialect)


def test_group_and_persistent_index(tmp_path):
    (tmp_path/'a.as').write_text('GOTO X$');(tmp_path/'b.as').write_text('LABEL X$')
    scope=resolve_source_scope(tmp_path,{'mode':'repository','language':'atlas'})
    index=SourceIndex(tmp_path)
    result=analyze_and_index_group(index,{'scope':scope['scope'],'selection_id':scope['selection_id'],'dialect':DIALECT})
    assert result['control_flow_coverage']=={'files_with_model':2,'files_in_scope':2,'partial_models':2}
    assert result['source_index']['state']=='indexed'
    view=result['graphs']['control_flow_view']['graph_view']
    assert not any(e['kind']=='control_jump' for e in view['edges'])
    assert index.lookup_group(result['analysis_revision'],collection='edges',lens='control_flow_view',kind='control_unresolved')['total']==1
    assert result['cross_file_candidates']['summary']['semantic_verified_count']==0


def test_large_sequential_model(tmp_path):
    model=flow(analyze(tmp_path,'APPLY X$'*5101))
    assert len(model['nodes'])==5103 and len(model['edges'])==5102
    assert outgoing(model,5101)==[('fallthrough',model['regions'][0]['exit_id'])]


def test_malformed_label_and_missing_declaration_rule(tmp_path):
    model=flow(analyze(tmp_path,'GOTO L$LABEL L + X$LABEL$'))
    assert all(outgoing(model,i)[0][0]=='unresolved' for i in (1,2,3))
    dialect=deepcopy(DIALECT);dialect['symbols']={}
    model=flow(analyze(tmp_path,'GOTO L$LABEL L$',dialect))
    assert all(outgoing(model,i)[0][0]=='unresolved' for i in (1,2))
