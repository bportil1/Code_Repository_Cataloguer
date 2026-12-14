from copy import deepcopy
from pathlib import Path

import pytest

from code_analyzer.atlas_graph_presentation import atlas_graph_view
from code_analyzer.language_providers.navigation import build_navigation_snapshot


def snapshot(tmp_path, name='main.as', text='TEST ALPHA$\nMEASURE VOLTAGE$\nEND$\n'):
    (tmp_path / name).write_text(text)
    return build_navigation_snapshot(name, tmp_path, include_provider_artifact=True)


def test_complete_candidate_graph_preserves_original_records(tmp_path):
    owner = snapshot(tmp_path)
    original = deepcopy(owner)
    view = atlas_graph_view(owner)
    graph = owner['provider_artifact']['graph']
    assert owner == original
    assert view['schema'] == 'pah-shared.graph-view@1'
    assert [n['id'] for n in view['nodes']] == [n['id'] for n in graph['nodes']]
    assert [(e['id'], e['source'], e['target'], e['kind']) for e in view['edges']] == [
        (e['id'], e['source'], e['target'], e['relationship']) for e in graph['edges']]
    assert view['display']['coverage'] == {'scope': 'exhaustive', 'total_nodes': 4, 'total_edges': 3}
    assert all(not e['traceable'] and e['directed'] for e in view['edges'])
    assert len({(n['position']['x'], n['position']['y']) for n in view['nodes']}) == 4
    assert 'not execution flow' in view['title']
    assert view == atlas_graph_view(owner)


def test_revision_binds_path_source_and_evidence(tmp_path):
    owner = snapshot(tmp_path)
    initial = atlas_graph_view(owner)['source_revision']
    assert atlas_graph_view(snapshot(tmp_path, 'other.as'))['source_revision'] != initial
    assert atlas_graph_view(snapshot(tmp_path, text='TEST BETA$'))['source_revision'] != initial
    owner['provider_artifact']['graph']['edges'][0]['evidence'] += ' changed'
    assert atlas_graph_view(owner)['source_revision'] != initial


@pytest.mark.parametrize('defect', ['duplicate_node', 'duplicate_edge', 'dangling', 'missing_statement', 'unverified'])
def test_invalid_graph_fails_without_truncation(tmp_path, defect):
    owner = snapshot(tmp_path)
    graph = owner['provider_artifact']['graph']
    if defect == 'duplicate_node': graph['nodes'].append(graph['nodes'][0])
    elif defect == 'duplicate_edge': graph['edges'].append(graph['edges'][0])
    elif defect == 'dangling': graph['edges'][0]['target'] = 'absent'
    elif defect == 'missing_statement': graph['nodes'][0]['statement_id'] = 'absent'
    else: owner['source_revision_verified'] = False
    with pytest.raises(ValueError): atlas_graph_view(owner)


def test_empty_and_large_graphs(tmp_path):
    empty = atlas_graph_view(snapshot(tmp_path, text=''))
    assert empty['nodes'] == [] and empty['edges'] == []
    view = atlas_graph_view(snapshot(tmp_path, text='END$\n' * 5001))
    assert len(view['nodes']) == 5001 and len(view['edges']) == 5000
    assert view['display']['coverage']['total_nodes'] == 5001
    assert view['nodes'][-1]['position']['y'] > 500000


def test_frontend_uses_common_local_asset_loader():
    web = Path(__file__).parents[1] / 'code_analyzer/web'
    app = (web / 'app.py').read_text()
    assert app.index('"shared_graph_loader.js"') < app.index('"repository_map.js"') < app.index('"atlas.js"')
    assert 'window.CodeAnalyzerSharedGraph.load()' in (web / 'static/atlas.js').read_text()
    assert 'id="atlas-graph-host" hidden' in (web / 'templates/report.html').read_text()
