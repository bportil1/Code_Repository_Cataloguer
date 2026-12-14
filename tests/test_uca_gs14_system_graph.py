"""The system view summarizes only original group evidence, including failures."""
import pytest

from code_analyzer.group_analysis import analyze_source_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.group_graph_presentation import system_graph_view
from code_analyzer.source_index import SourceIndex
from code_analyzer.group_analysis import analyze_and_index_group


def run(root, lang='atlas', **options):
    scope = resolve_source_scope(root, {'mode':'repository','language':lang})
    return analyze_source_group(root, {'scope':scope['scope'],'selection_id':scope['selection_id'],**options})


def test_system_projection_retains_all_cross_file_pairs(tmp_path):
    (tmp_path/'main.as').write_text('CALL A$CALL A$CALL B$')
    (tmp_path/'a.as').write_text('PROCEDURE A$')
    (tmp_path/'b.as').write_text('PROCEDURE A$PROCEDURE B$')
    result = run(tmp_path, dialect={'symbols':{'profile':'illustrative'}})
    system = result['system_graph']; view = system['graph_view']
    assert view['source_revision'] == result['analysis_revision']
    assert len(view['nodes']) == 3 and len(view['edges']) == 2
    assert all(not e['traceable'] and e['directed'] and e['presentation']['dashed'] for e in view['edges'])
    detailed = result['graphs']['graph_view']
    cross = {m['id']:m['cross_file_record'] for m in detailed['evidence'] if m['kind']=='cross_file_edge'}
    pair_records = [m for m in system['evidence'] if m['kind']=='file_pair']
    assert {i for m in pair_records for i in m['candidate_edge_ids']} == set(cross)
    assert sum(len(m['candidate_edge_ids']) for m in pair_records) == 5
    for m in pair_records:
        assert all(cross[i]['reference']['source_id']==m['file_pair']['source_id'] and
                   cross[i]['target']['source_id']==m['file_pair']['target_id'] for i in m['candidate_edge_ids'])
    assert result == run(tmp_path, dialect={'symbols':{'profile':'illustrative'}})
    assert view['display']['coverage']['total_edges'] == 2


def test_system_view_includes_unavailable_and_stale_files(tmp_path, monkeypatch):
    import code_analyzer.group_analysis as group
    for path in ('a.as','b.as','c.as'):
        (tmp_path/path).write_text('END$')
    original=group.atlas_syntax_response
    def mutate(path,root,config):
        if path=='c.as':
            (root/'a.as').write_text('MEASURE X$')
            raise ValueError('unavailable')
        return original(path,root,config)
    monkeypatch.setattr(group,'atlas_syntax_response',mutate)
    result=run(tmp_path)
    view=result['system_graph']['graph_view']
    assert not result['complete']
    assert {n['label']:n['group'] for n in view['nodes']} == {'a.as':'stale','b.as':'analyzed','c.as':'failed'}
    assert not view['edges'] and 'partial' in view['title']
    assert len(result['system_graph']['evidence'])==3


def test_python_file_overview_and_existing_index(tmp_path):
    (tmp_path/'a.py').write_text('import b\n')
    (tmp_path/'b.py').write_text('x = 1\n')
    scope=resolve_source_scope(tmp_path,{'mode':'repository','language':'python'})
    result=analyze_and_index_group(SourceIndex(tmp_path),{'scope':scope['scope'],'selection_id':scope['selection_id']})
    assert result['source_index']['state']=='indexed'
    view=result['system_graph']['graph_view']
    assert len(view['nodes'])==2 and not view['edges']  # no new Python import inference
    assert set(result['graphs']) == {'ast_graph_view','source_sequence_view','control_flow_view'}


def test_file_overview_has_no_file_or_pair_ceiling():
    n=5101
    rows=[{'source_id':str(i),'status':'analyzed','path':f'{i}.as'} for i in range(n)]
    deps=[{'source_id':'0','target_id':str(i),'candidate_edge_count':1} for i in range(1,n)]
    graph={'graph_view':{'evidence':[{'id':str(i),'kind':'cross_file_edge','cross_file_record':{
        'reference':{'source_id':'0'},'target':{'source_id':str(i)}}} for i in range(1,n)]}}
    result=system_graph_view(rows,graph,'revision',complete=True,candidates={'file_dependencies':deps})
    assert len(result['graph_view']['nodes'])==n
    assert len(result['graph_view']['edges'])==n-1
    assert len(result['evidence'])==2*n-1


def test_invalid_file_pair_mapping_rejected():
    rows=[{'source_id':'a','status':'analyzed','path':'a.as'},{'source_id':'b','status':'analyzed','path':'b.as'}]
    with pytest.raises(ValueError,match='differs'):
        system_graph_view(rows,{},'revision',complete=True,candidates={'file_dependencies':[
            {'source_id':'a','target_id':'b','candidate_edge_count':1}]})
