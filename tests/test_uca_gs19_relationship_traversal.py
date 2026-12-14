"""Evidence traversal must not turn candidate links into resolved semantics."""
import json
import sqlite3

import pytest

from code_analyzer import CodeAnalyzer
from code_analyzer.relationship_traversal import traverse
from code_analyzer.source_index import SourceIndex, SourceIndexError
from test_uca_gs18_relationship_evidence import analyze


@pytest.fixture
def atlas_index(tmp_path):
    for name, text in {
        'a.as': 'PROCEDURE alpha$CALL beta$CALL beta$CALL missing$END PROCEDURE$',
        'b.as': 'PROCEDURE beta$CALL gamma$END PROCEDURE$',
        'c.as': 'PROCEDURE gamma$CALL alpha$END PROCEDURE$',
        'd.as': 'PROCEDURE beta$END PROCEDURE$',
        'isolated.as': 'END$',
    }.items():
        (tmp_path / name).write_text(text)
    result = analyze(tmp_path, 'atlas', {'symbols': {'profile': 'illustrative'},
        'block_rules': [{'opener':'PROCEDURE','closer':'END PROCEDURE'}]})
    index = SourceIndex(tmp_path); index.record_group(result)
    return index, result['analysis_revision']


def test_indexed_filters_preserve_all_alternatives(atlas_index):
    index, rev = atlas_index
    result = index.lookup_relationships(rev, kind='call', target_path='b.as',
        facet='cross_file_dependency_candidate', status='ambiguous', language='atlas',
        basis='opt_in_reference_introducer')
    assert result['total'] == 2
    for r in result['items']:
        assert {t['path'] for t in r['targets']} == {'b.as','d.as'}
        target = next(t for t in r['targets'] if t['path'] == 'b.as')
        assert index.lookup_relationships(rev, target_node=target['graph_node_id'])['total'] == 2
        assert index.lookup_relationships(rev, target_node=target['graph_node_id'], target_path='d.as')['total'] == 0
        assert index.lookup_relationships(rev, source_node=r['source']['graph_node_id'], kind='call')['total'] == 1
    assert index.lookup_relationships(rev, kind='call', status='unresolved')['total'] == 1
    with sqlite3.connect(index.path) as conn:
        assert conn.execute('PRAGMA foreign_key_check').fetchall() == []
        assert conn.execute('SELECT COUNT(*) FROM provider_relationship_targets').fetchone()[0] >= 6
        assert conn.execute('SELECT COUNT(*) FROM provider_relationship_facets').fetchone()[0] >= 4


def test_neighborhood_direction_depth_pagination(atlas_index):
    index, rev = atlas_index
    kwargs = dict(level='file', seed='a.as', depth=1)
    out = index.traverse_relationships(rev, **kwargs, limit=2)
    assert out['total'] == 4 and out['reached_node_count'] == 3
    second = index.traverse_relationships(rev, **kwargs, limit=2, offset=2)
    assert {i['to'] for i in out['items']+second['items']} == {'b.as','d.as'}
    assert len({(i['relationship_id'],i['target_ordinal']) for i in out['items']+second['items']}) == 4
    incoming = index.traverse_relationships(rev, **kwargs, direction='incoming')
    assert [(i['from'],i['to']) for i in incoming['items']] == [('c.as','a.as')]
    both = index.traverse_relationships(rev, **kwargs, direction='both')
    assert both['total'] == 5 and both['reached_node_count'] == 4
    all_reachable = index.traverse_relationships(rev, seed='a.as')
    assert all_reachable['total'] == 6 and all_reachable['reached_node_count'] == 4
    zero = index.traverse_relationships(rev, seed='a.as', depth=0)
    assert zero['total'] == 0 and zero['reached_node_count'] == 1
    isolated = index.traverse_relationships(rev, seed='isolated.as')
    assert isolated['total'] == 0 and isolated['reached_node_count'] == 1


def test_shortest_paths_cycles_and_filters(atlas_index):
    index, rev = atlas_index
    path = CodeAnalyzer(index.root).traverse_relationship_evidence(rev, operation='path', seed='a.as', target='c.as')
    assert path['found'] and path['distance'] == 2
    assert [(i['from'],i['to']) for i in path['items']] == [('a.as','b.as'),('b.as','c.as')]
    assert all(i['semantic_status']=='unverified' and not i['execution_observed'] for i in path['items'])
    assert not index.traverse_relationships(rev, operation='path', seed='d.as', target='a.as')['found']
    assert index.traverse_relationships(rev, operation='path', seed='a.as', target='a.as')['distance'] == 0
    cycles = index.traverse_relationships(rev, operation='cycles')
    assert cycles['items'] == [{'members':['a.as','b.as','c.as'],'internal_link_count':4}]
    assert index.traverse_relationships(rev, operation='cycles', status='unique_candidate')['total'] == 0
    assert index.traverse_relationships(rev, operation='cycles', kind='resource_association')['total'] == 0


def test_node_traversal_does_not_connect_python_calls_to_declarations(tmp_path):
    (tmp_path/'a.py').write_text('from b import f\nf()\nwhile x:\n    x = g()\n')
    (tmp_path/'b.py').write_text('def f():\n    pass\n')
    index = SourceIndex(tmp_path); group = analyze(tmp_path,'python'); index.record_group(group); rev = group['analysis_revision']
    call = index.lookup_relationships(rev, kind='call')['items'][0]
    node = call['source']['graph_node_id']; target = call['targets'][0]['graph_node_id']
    q = index.traverse_relationships(rev, level='node', seed=node, kind='call')
    assert q['total'] == 1 and q['items'][0]['to'] == target
    assert index.traverse_relationships(rev, level='node', seed=target, direction='incoming', kind='call')['total'] == 1
    assert index.traverse_relationships(rev, seed='a.py')['total'] == 0
    assert index.traverse_relationships(rev, level='node', operation='cycles', kind='control_transfer')['total'] >= 1
    assert index.traverse_relationships(rev, level='node', operation='cycles', kind='call')['total'] == 0


def test_stale_and_legacy_revision_protection(atlas_index):
    index, rev = atlas_index
    (index.root/'a.as').write_text('END$')
    with pytest.raises(SourceIndexError, match='stale'):
        index.traverse_relationships(rev, operation='cycles')
    historical = index.traverse_relationships(rev, operation='cycles', allow_historical=True)
    assert historical['status']['state']=='stale' and historical['total']==1
    with sqlite3.connect(index.path) as conn:
        config = json.loads(conn.execute('SELECT configuration_json FROM provider_revisions').fetchone()[0])
        del config['relationship_traversal_index']
        conn.execute('UPDATE provider_revisions SET configuration_json=?',(json.dumps(config),))
        conn.execute('DELETE FROM provider_relationship_targets'); conn.execute('DELETE FROM provider_relationship_facets')
    assert index.lookup_relationships(rev, allow_historical=True)['total'] > 0
    with pytest.raises(SourceIndexError, match='predates relationship traversal'):
        index.traverse_relationships(rev, operation='cycles', allow_historical=True)
    with pytest.raises(SourceIndexError, match='predates relationship traversal'):
        index.lookup_relationships(rev, target_path='b.as', allow_historical=True)


@pytest.mark.parametrize('kwargs', [dict(seed='missing.as'),dict(seed='a.as',depth=-1),dict(seed='a.as',depth=True),
    dict(seed='a.as',direction='sideways'),dict(seed='a.as',level='invalid'),dict(operation='cycles',seed='a.as'),
    dict(operation='path',seed='a.as',target='b.as',direction='incoming'),dict(operation='path',seed='a.as'),
    dict(seed='a.as',target='b.as'),dict(seed='a.as',allow_historical='yes'),dict(seed='a.as',limit=0)])
def test_invalid_parameters(atlas_index, kwargs):
    index, rev = atlas_index
    with pytest.raises(ValueError):
        index.traverse_relationships(rev, **kwargs)


def test_iterative_traversal_large_cycle_without_caps():
    def ep(i): return {'path':str(i),'graph_node_id':str(i)}
    n = 5101
    records = [{'id':str(i),'source':ep(i),'targets':[ep((i+1)%n)],'kind':'control_transfer','status':'candidate',
        'facets':[],'basis':'provider_control_flow','semantic_status':'unverified','execution_observed':False} for i in range(n)]
    cycles = traverse(records, level='node', operation='cycles')
    assert cycles['items'][0]['internal_link_count'] == n and len(cycles['items'][0]['members']) == n
    path = traverse(records, level='node', operation='path', seed='0', target=str(n-1), offset=5099)
    assert path['distance'] == n-1 and len(path['items']) == 1
    neighborhood = traverse(records, level='node', operation='neighborhood', seed='0', offset=5100)
    assert neighborhood['total']==n and len(neighborhood['items'])==1
    loop = traverse([{**records[0], 'targets':[ep(0)]}], level='node', operation='cycles')
    assert loop['items']==[{'members':['0'],'internal_link_count':1}]
