"""Authored fixtures for partial candidate control flow and dependencies."""
import random
from code_analyzer.language_providers._atlas_engine import analyze_source, analysis_config_from_dialect, validate_source
from code_analyzer.language_providers.atlas_standard_flow import build_standard_flow
from code_analyzer.control_flow import control_flow_projection
from code_analyzer.source_analysis import atlas_syntax_response

CONFIG=analysis_config_from_dialect({'profile':'ieee-716-1989'})


def source(*lines):
    return ''.join('        '+s+'\n' for s in lines)


def inspect(text):
    result=analyze_source(text,config=CONFIG)
    a=result.to_dict()
    assert result.parsed.to_source()==text
    assert [e.to_dict() for e in result.edges]==a['graph']['edges']
    assert a['standard_transfer_evidence']==validate_source(text,config=CONFIG)['standard_transfer_evidence']
    f=build_standard_flow(a,source_revision='test')
    normalized, view=control_flow_projection(f,a['structural_ast'],relative_path='fixture.as',source_revision='test')
    assert f['coverage']=='partial' and f['analysis_kind']=='candidate'
    assert all(e['certainty']!='static' for e in f['edges'])
    assert len(view['edges'])==len(f['edges'])
    return a, f


def links(flow):
    return {(e['source'],e['target'],e['kind']) for e in flow['edges']}


def s(i): return f'ieee-flow:stmt-{i:06d}'


def test_if_else_no_cross_branch_fallthrough():
    a,f=inspect(source('BEGIN, ATLAS PROGRAM$', "IF, 'X', THEN$", 'RESET, TIMER ALL$', 'ELSE$',
                       'RESET, TIMER ALL$', 'END, IF$', 'FINISH$', 'TERMINATE, ATLAS PROGRAM$'))
    e=links(f)
    assert {(s(2),s(3),'true'),(s(2),s(4),'false'),(s(3),s(6),'fallthrough'),(s(4),s(5),'fallthrough'),
            (s(5),s(6),'fallthrough'),(s(6),s(7),'fallthrough')} <= e
    assert not any(x[0]==s(3) and x[1]==s(4) for x in e)
    assert [x['kind'] for x in f['edges'] if x['source']==s(7)]==['exit']


def test_loop_leave_and_finish_no_invented_return():
    _,f=inspect(source('BEGIN, ATLAS PROGRAM$', "DEFINE, 'P', PROCEDURE$", "WHILE, 'A', THEN$", 'LEAVE, WHILE$',
                       'END, WHILE$', 'FINISH$', "END, 'P'$", "PERFORM, 'P'$", 'FINISH$', 'TERMINATE, ATLAS PROGRAM$'))
    assert {(s(3),s(4),'true'),(s(3),s(6),'false'),(s(4),s(6),'break'),(s(5),s(3),'loop_back')} <= links(f)
    assert [e['kind'] for e in f['edges'] if e['source']==s(8)]==['unresolved']
    assert [e['kind'] for e in f['edges'] if e['source']==s(6)]==['exit']
    assert len(f['regions'])==2


def test_source_local_call_type_and_external_dependencies():
    a,f=inspect(source('BEGIN, ATLAS PROGRAM$', "DECLARE, GLOBAL, TYPE, 'T' IS INTEGER$", "DECLARE, VARIABLE, 'X' IS 'T'$",
        "DEFINE, 'P', PROCEDURE$", 'RESET, TIMER ALL$', "END, 'P'$", "PERFORM, 'P'$", 'FINISH$', 'TERMINATE, ATLAS PROGRAM$',
        "BEGIN, ATLAS MODULE 'M'$", "DECLARE, EXTERNAL, TYPE, 'T' IS INTEGER$", "TERMINATE, ATLAS MODULE 'M'$"))
    ev=a['standard_transfer_evidence']; d=ev['dependencies']
    assert {x['kind'] for x in d}=={'procedure_call_candidate','named_type_candidate','external_global_candidate'}
    call=next(x for x in d if x['kind']=='procedure_call_candidate')
    assert (call['source_statement_id'],call['target_statement_id'])==('stmt-000007','stmt-000004')
    edges={e['id']:e for e in a['graph']['edges']}
    assert all(edges[x['id']]['semantic_status']=='unverified' for x in d)
    assert ev['transfers'][0]['status']=='local_procedure_candidate_parameters_pending'
    assert 'standard_transfer_evidence' not in analyze_source('FINISH$').to_dict()


def test_calls_unresolved_and_malformed():
    a,f=inspect(source('BEGIN, ATLAS PROGRAM$', "PERFORM, 'P'$", "DEFINE, 'P', PROCEDURE$", "PERFORM, 'P'$", "END, 'P'$",
          "PERFORM, 'P' EXTRA$", 'GO TO, STEP 000100$', 'FINISH, EXTRA$', 'TERMINATE, ATLAS PROGRAM$'))
    assert [r['status'] for r in a['standard_transfer_evidence']['transfers']]==[
       'not_previously_defined','recursive_call_not_supported','invalid_transfer_envelope','step_and_branch_flag_resolution_pending','invalid_transfer_envelope']
    assert not a['standard_transfer_evidence']['dependencies']
    for i in (2,4,6,7,8): assert all(e['kind']=='unresolved' for e in f['edges'] if e['source']==s(i))


def test_unvalidated_do_and_step_leave_stop():
    a,f=inspect(source('BEGIN, ATLAS PROGRAM$', "FOR, 'I'=1 THRU 3, THEN$", 'LEAVE, FOR STEP 000100$', 'END, FOR$',
        'DO, SIMULTANEOUS$', 'RESET, TIMER ALL$', 'END, DO$', 'FINISH$', 'TERMINATE, ATLAS PROGRAM$'))
    assert [e['kind'] for e in f['edges'] if e['source']==s(3)]==['unresolved']
    assert [e['kind'] for e in f['edges'] if e['source']==s(5)]==['unresolved']
    assert s(6) not in {n['id'] for n in f['nodes']}
    assert 'stmt-000006' in {n['id'] for n in a['structural_ast']['nodes']}


def test_revision_and_source_navigation(tmp_path):
    text=source('BEGIN, ATLAS PROGRAM$', 'FINISH$', 'TERMINATE, ATLAS PROGRAM$')
    (tmp_path/'test.as').write_text(text)
    r=atlas_syntax_response('test.as',tmp_path,CONFIG)
    f=r['snapshot']['provider_artifact']['control_flow']
    assert f['source_revision']==r['ast_graph_view']['source_revision']
    assert r['control_flow_view']['source_revision']==f['analysis_revision']
    n=next(n for n in f['nodes'] if n['id']==s(2))
    assert 'FINISH' in text[n['span']['start']['offset']:n['span']['end']['offset']]


def test_malformed_random_projection():
    rng=random.Random(7168)
    choices=['BEGIN, ATLAS PROGRAM$', 'TERMINATE, ATLAS PROGRAM$', "IF, 'X', THEN$", 'ELSE$', 'END, IF$',
             "DEFINE, 'P', PROCEDURE$", "END, 'P'$", 'RESET, TIMER ALL$', 'DO, SIMULTANEOUS$', 'END, DO$',
             "PERFORM, 'P'$", 'FINISH$', 'GO TO, STEP 000100$', 'LEAVE, IF$', 'UNRECOGNIZED$']
    for _ in range(30): inspect(source(*rng.choices(choices,k=30)))


def test_deep_flow_iterative():
    depth=2000
    text=source('BEGIN, ATLAS PROGRAM$', *(["IF, 'X', THEN$"]*depth+['FINISH$']+['END, IF$']*depth), 'TERMINATE, ATLAS PROGRAM$')
    a=analyze_source(text,config=CONFIG).to_dict()
    f=build_standard_flow(a,source_revision='test')
    assert sum(n['kind']=='condition' for n in f['nodes'])==depth
    assert sum(e['kind']=='true' for e in f['edges'])==depth
