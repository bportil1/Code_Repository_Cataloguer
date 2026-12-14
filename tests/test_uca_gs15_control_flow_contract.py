"""Explicit synthetic provider CFGs, not language-specific control analysis."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from code_analyzer.control_flow import attach_control_flow, CONTROL_FLOW_ROLE
from code_analyzer.language_providers.contracts import CONTROL_FLOW_SCHEMA
from code_analyzer.source_analysis import python_syntax_response, atlas_syntax_response
from code_analyzer.language_providers._atlas_engine.dialect import analysis_config_from_dialect
from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex


def example_flow(response, *, candidate=False):
    """Test-only explicit model for a synthetic input with two statements."""
    statements = [n for n in response['snapshot']['provider_artifact']['structural_ast']['nodes']
                  if n.get('syntax_role') == 'statement']
    first, second = (n['id'] for n in statements[:2])
    certainty = 'candidate' if candidate else 'static'
    nodes = [dict(id=i, kind=k, name=name, region_id='r', syntax_id=anchor)
             for i,k,name,anchor in [('entry','entry','Entry',None), ('condition','condition','Condition',first),
                                       ('body','statement','Body',second), ('exit','exit','Exit',None)]]
    edges = [dict(id=i, source=a, target=b, kind=k, certainty=certainty,
                  syntax_ids=anchors, evidence='Explicit synthetic fixture rule')
             for i,a,b,k,anchors in [('e1','entry','condition','entry',[first]),
                 ('e2','condition','body','true',[first]), ('e3','condition','exit','false',[first]),
                 ('e4','body','condition','loop_back',[second])]]
    return {'schema': CONTROL_FLOW_SCHEMA, 'source_revision': response['ast_graph_view']['source_revision'],
            'analysis_kind': certainty, 'coverage':'supported_constructs', 'configuration':{'fixture':1},
            'limitations':['Synthetic test model, not a language producer'],
            'regions':[{'id':'r','name':'Synthetic region','entry_id':'entry','exit_id':'exit'}],
            'nodes':nodes,'edges':edges}


@pytest.fixture
def source(tmp_path):
    (tmp_path/'a.py').write_text('while flag:\n    x = 1\n')
    return python_syntax_response('a.py', tmp_path, include_control_flow=False)


def test_no_producer_infers_control_flow(source, tmp_path):
    assert 'control_flow_view' not in source
    assert 'control_flow' not in source['snapshot']['provider_artifact']
    (tmp_path/'a.as').write_text('BEGIN$END$')
    assert 'control_flow_view' not in atlas_syntax_response('a.as',tmp_path,analysis_config_from_dialect(None))


def test_projection_preserves_explicit_branches_cycles_and_original_source(source):
    model = example_flow(source)
    result = attach_control_flow(source,model)
    flow = result['snapshot']['provider_artifact']['control_flow']
    view = result['control_flow_view']
    assert view['graph_role']==CONTROL_FLOW_ROLE
    assert view['source_revision']==flow['analysis_revision'] != model['source_revision']
    assert result['ast_graph_view']==source['ast_graph_view']
    assert 'control_flow' not in source['snapshot']['provider_artifact']
    assert flow['edges']==model['edges']
    assert {e['kind'] for e in view['edges']}=={'control_entry','control_true','control_false','control_loop_back'}
    assert all(e['directed'] and not e['traceable'] for e in view['edges'])
    assert flow['nodes'][0]['navigation_span'] is None
    anchor = next(n for n in source['snapshot']['provider_artifact']['structural_ast']['nodes'] if n['id']==flow['nodes'][2]['syntax_id'])
    assert flow['nodes'][2]['navigation_span']==anchor.get('navigation_span',anchor['span'])
    assert result == attach_control_flow(source,model)
    model['configuration']['fixture']=2
    assert attach_control_flow(source,model)['control_flow_view']['source_revision'] != view['source_revision']
    with pytest.raises(ValueError,match='already attached'):
        attach_control_flow(result,model)


def test_candidate_and_explicit_unresolved_boundary(tmp_path):
    (tmp_path/'a.as').write_text('BEGIN$END$')
    response=atlas_syntax_response('a.as',tmp_path,analysis_config_from_dialect(None))
    model=example_flow(response,candidate=True)
    model['coverage']='partial'
    model['nodes'].append({'id':'unknown','kind':'unresolved','region_id':'r','name':'Unsupported transfer'})
    model['edges'].append({'id':'e5','source':'body','target':'unknown','kind':'unresolved','certainty':'unresolved',
                           'syntax_ids':[model['nodes'][2]['syntax_id']],'evidence':'Unmodeled transfer'})
    result=attach_control_flow(response,model)
    assert all(e['presentation']['dashed'] for e in result['control_flow_view']['edges'])
    assert 'partial' in result['control_flow_view']['title']
    model['coverage']='supported_constructs'
    with pytest.raises(ValueError,match='partial'):
        attach_control_flow(response,model)


@pytest.mark.parametrize('change,match',[
    (lambda f:f.update(source_revision='wrong'),'revision'),
    (lambda f:f['nodes'].append(deepcopy(f['nodes'][0])),'duplicate'),
    (lambda f:f['edges'][0].update(id='entry'),'overlap'),
    (lambda f:f['edges'][0].update(target='missing'),'within one region'),
    (lambda f:f['nodes'][1].update(syntax_id='missing'),'syntax anchor'),
    (lambda f:f['edges'][1].update(kind='adjacent_in_source'),'typed transfer'),
    (lambda f:f['edges'][1].update(evidence=''),'explicit evidence'),
    (lambda f:f['edges'][1].update(syntax_ids=[]),'syntax evidence'),
    (lambda f:f['edges'][1].update(syntax_ids=['missing']),'syntax anchor'),
    (lambda f:f['edges'][1].update(target='entry'),'boundary'),
    (lambda f:f['edges'][1].update(source='exit'),'boundary'),
    (lambda f:f['regions'][0].update(exit_id='body'),'entry and exit'),
    (lambda f:f.update(analysis_kind='candidate'),'cannot assert static'),
    (lambda f:f.update(coverage='partial',limitations=[]),'limitations'),
    (lambda f:f['edges'][0].update(target=[]),'within one region'),
])
def test_invalid_contract_rejected(source,change,match):
    flow=example_flow(source);change(flow)
    with pytest.raises(ValueError,match=match): attach_control_flow(source,flow)


def test_unbounded_projection(source):
    flow=example_flow(source)
    anchor=flow['nodes'][2]['syntax_id']
    for i in range(5101):
        flow['nodes'].append(dict(id=f'n{i}',kind='statement',name='Occurrence',region_id='r',syntax_id=anchor))
        flow['edges'].append(dict(id=f'edge{i}',source='condition' if i==0 else f'n{i-1}',target=f'n{i}',kind='fallthrough',
                                  certainty='static',syntax_ids=[anchor],evidence='Explicit synthetic fixture rule'))
    view=attach_control_flow(source,flow)['control_flow_view']
    assert len(view['nodes'])==5105 and len(view['edges'])==5105


def test_optional_group_aggregation_and_index(tmp_path,monkeypatch):
    import code_analyzer.group_analysis as group
    for name in ['a.py','b.py']:
        (tmp_path/name).write_text('while flag:\n    x = 1\n')
    scope=resolve_source_scope(tmp_path,{'mode':'repository','language':'python'})
    request={'scope':scope['scope'],'selection_id':scope['selection_id']}
    index=SourceIndex(tmp_path)
    monkeypatch.setattr(group,'python_syntax_response',lambda p,r: python_syntax_response(p,r,include_control_flow=False))
    plain=analyze_and_index_group(index,request)
    assert 'control_flow_view' not in plain['graphs']
    def fake_provider(path,root):
        response=python_syntax_response(path,root,include_control_flow=False)
        return attach_control_flow(response,example_flow(response)) if path=='a.py' else response
    monkeypatch.setattr(group,'python_syntax_response',fake_provider)
    result=analyze_and_index_group(index,request)
    assert result['source_index']['state']=='indexed'
    assert result['analysis_revision']!=plain['analysis_revision']
    assert result['control_flow_coverage']=={'files_with_model':1,'files_in_scope':2,'partial_models':0}
    view=result['graphs']['control_flow_view']['graph_view']
    assert len(view['nodes'])==5 and len(view['edges'])==5
    assert sum(e['kind']=='file_contains' for e in view['edges'])==1
    rows=index.lookup_group(result['analysis_revision'],lens='control_flow_view',kind='condition')['items']
    assert len(rows)==1 and rows[0]['evidence']['syntax_anchor']['id']==rows[0]['evidence']['provider_record']['syntax_id']
    edges=index.lookup_group(result['analysis_revision'],collection='edges',lens='control_flow_view',kind='control_loop_back')['items']
    assert edges[0]['evidence']['provider_record']['kind']=='loop_back'
    assert index.lookup_group(plain['analysis_revision'],lens='control_flow_view')['total']==0


def test_real_shared_graph_contract(source):
    module=os.environ.get('PAH_SHARED_GRAPH_MODULE')
    if not module or not Path(module).is_file() or not shutil.which('node'):
        pytest.skip('Local shared renderer and Node required')
    view=attach_control_flow(source,example_flow(source))['control_flow_view']
    # Existing shared normalization is the same one used by the workbench.
    script="""import fs from 'node:fs'; import {pathToFileURL} from 'node:url';
const api=await import(pathToFileURL(process.argv[1]).href);
const view=JSON.parse(fs.readFileSync(0,'utf8'));
const normalized=api.validateInteractiveGraphView(view);
if(normalized.nodes.length!==4||normalized.edges.length!==4) throw Error('lost records');"""
    run=subprocess.run(['node','--input-type=module','-e',script,module],input=json.dumps(view),text=True,capture_output=True)
    assert run.returncode==0,run.stderr


def test_no_implicit_transfer_across_regions(source):
    model=example_flow(source)
    model['regions'].append({'id':'r2','name':'Other region','entry_id':'entry2','exit_id':'exit2'})
    model['nodes'] += [{'id':k+'2','kind':k,'region_id':'r2','name':k} for k in ('entry','exit')]
    model['edges'].append({'id':'bad','source':'body','target':'exit2','kind':'return','certainty':'static',
                           'syntax_ids':[model['nodes'][2]['syntax_id']],'evidence':'Invalid cross-region transfer'})
    with pytest.raises(ValueError,match='within one region'):
        attach_control_flow(source,model)
