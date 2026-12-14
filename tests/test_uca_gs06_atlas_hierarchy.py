"""Detailed source-linked structures; these fixtures are not verified ATLAS grammar."""
from copy import deepcopy
from pathlib import Path

import pytest

from code_analyzer.atlas_graph_presentation import atlas_graph_view
from code_analyzer.language_providers._atlas_engine import (
    analyze_source, analyze_file, analysis_config_from_dialect, parse_source, build_hierarchy, validate_source,
)
from code_analyzer.language_providers.navigation import build_navigation_snapshot
from code_analyzer.syntax_tree_presentation import syntax_tree_graph_view

FIXTURE = Path(__file__).parent / 'fixtures/atlas/nested.as'


def records(tree):
    return {n['id']: n for n in tree['nodes']}


def test_nested_block_candidates_and_flat_records_are_synchronized():
    result = analyze_file(FIXTURE)
    data = result.to_dict()
    tree = data['structural_ast']
    nodes = records(tree)
    assert len(nodes) == len(tree['nodes'])
    assert tree['root_ids'] == ['block-000001', 'stmt-000008']
    assert nodes['block-000003']['parent_id'] == 'block-000001'
    assert nodes['block-000003']['closer_statement_id'] == 'stmt-000005'
    assert nodes['block-000001']['closer_statement_id'] == 'stmt-000007'
    assert nodes['stmt-000001']['parent_id'] == nodes['stmt-000007']['parent_id'] == 'block-000001'
    assert nodes['stmt-000004']['parent_id'] == 'block-000003'
    assert nodes['stmt-000006']['parent_id'] == 'block-000001'
    assert nodes['stmt-000008']['boundary_role'] == 'unpaired_closer'
    assert tree['summary']['complete_block_candidates'] == 2
    assert tree['summary']['unpaired_closing_statements'] == 1
    assert not tree['diagnostics']
    assert not tree['summary']['grammar_validated']
    assert len(data['statements']) == 8
    assert data['summary']['graph_node_count'] == 11  # original statement + operation graph unchanged
    assert result.parsed.to_source() == FIXTURE.read_text()
    for stmt in data['statements']:
        assert nodes[stmt['id']]['span'] == stmt['span']
    groups = [n for n in nodes.values() if n['kind'] == 'punctuation_group']
    assert len(groups) == 3
    assert any(nodes[n['parent_id']]['kind'] == 'punctuation_group' for n in groups)


def test_significant_tokens_and_exact_spans_including_delimiters():
    text = '10 BEGIN X$\r\n// END$\r\nMEASURE ("😀$", [2])$\nEND$\n'
    result = analyze_source(text, config=analysis_config_from_dialect({'line_comments':['//']}))
    tree = result.to_dict()['structural_ast']
    tokens = [n for n in tree['nodes'] if n['kind'] == 'token']
    assert [n['name'] for n in tokens] == ['10','BEGIN','X','$','MEASURE','(','"😀$"',',','[','2',']',')','$','END','$']
    for token in tokens:
        assert text[token['span']['start']['offset']:token['span']['end']['offset']] == token['name']
    assert result.parsed.to_source() == text
    assert tree['summary']['complete_block_candidates'] == 1


def test_configured_multiword_and_nested_block_recovery():
    text = 'BEGIN A$IF VALUE$END$MEASURE X$END IF$END$END IF$'
    rules = [{'opener':'begin', 'closer':'end'}, {'opener':'if','closer':'end if'}]
    data = analyze_source(text, config=analysis_config_from_dialect({'block_rules':rules})).to_dict()
    tree = data['structural_ast']
    nodes = records(tree)
    assert nodes['stmt-000003']['boundary_role'] == 'unpaired_closer'
    assert nodes['stmt-000004']['parent_id'] == 'block-000002'
    assert nodes['block-000002']['closer_statement_id'] == 'stmt-000005'
    assert nodes['block-000001']['closer_statement_id'] == 'stmt-000006'
    assert tree['summary']['unpaired_closing_statements'] == 2
    assert [d['code'] for d in data['diagnostics']] == ['HIERARCHY_MISMATCHED_CLOSER']
    assert data['configuration']['block_rules'] == [{'opener':'BEGIN','closer':'END'},{'opener':'IF','closer':'END IF'}]


def test_unclosed_candidates_and_incomplete_statements_strict_mode():
    text = 'BEGIN A$BEGIN B$MEASURE (X$END'
    data = analyze_source(text, config=analysis_config_from_dialect({'strict':True})).to_dict()
    tree = data['structural_ast']
    nodes = records(tree)
    assert tree['summary']['incomplete_block_candidates'] == 2
    assert all(n['closer_statement_id'] is None for n in tree['nodes'] if n['kind'] == 'block_candidate')
    assert nodes['block-000001']['span']['end']['offset'] == len(text)
    assert nodes['stmt-000004']['boundary_role'] is None
    assert [d['severity'] for d in tree['diagnostics']] == ['error','error']
    assert any(n['kind'] == 'punctuation_group' and n['status'] == 'unclosed' for n in tree['nodes'])
    assert data['summary']['error_count'] >= 4
    validated = validate_source(text, config=analysis_config_from_dialect({'strict':True}))
    assert validated['structural_ast_summary'] == tree['summary']
    assert {d['code'] for d in validated['diagnostics']} >= {'HIERARCHY_UNCLOSED_BLOCK','PARSE_UNTERMINATED_STATEMENT'}


def test_disable_rules_and_no_false_close_inside_literals_groups_or_suffix():
    text = 'BEGIN A$MEASURE "END"$MEASURE (END)$END IF$END X$END$'
    tree = analyze_source(text).to_dict()['structural_ast']
    assert records(tree)['block-000001']['closer_statement_id'] == 'stmt-000006'
    no_rules = analyze_source(text, config=analysis_config_from_dialect({'block_rules':[]})).to_dict()['structural_ast']
    assert len(no_rules['root_ids']) == 6
    assert not any(n['kind']=='block_candidate' for n in no_rules['nodes'])


@pytest.mark.parametrize('rules', [None, {}, ['BEGIN'], [{'opener':'BEGIN'}],
    [{'opener':'','closer':'END'}], [{'opener':'BEGIN!','closer':'END'}],
    [{'opener':'BEGIN','closer':'BEGIN'}],
    [{'opener':'BEGIN','closer':'END'}, {'opener':'begin','closer':'STOP'}],
    [{'opener':'BEGIN','closer':'END'}, {'opener':'IF','closer':'end'}]])
def test_invalid_block_rules(rules):
    with pytest.raises(ValueError):
        analysis_config_from_dialect({'block_rules':rules})


def test_syntax_graph_view_preserves_parent_links_and_revision(tmp_path):
    (tmp_path / 'a.as').write_bytes(FIXTURE.read_bytes())
    snap = build_navigation_snapshot('a.as', tmp_path, include_provider_artifact=True)
    candidate = atlas_graph_view(snap)
    tree = snap['provider_artifact']['structural_ast']
    view = syntax_tree_graph_view(tree, relative_path='a.as', source_revision=candidate['source_revision'])
    assert view['source_revision'] == candidate['source_revision']
    assert view['view_id'] != candidate['view_id']
    assert [n['id'] for n in view['nodes']] == [n['id'] for n in tree['nodes']]
    assert [(e['source'],e['target']) for e in view['edges']] == [(n['parent_id'],n['id']) for n in tree['nodes'] if n['parent_id'] is not None]
    assert all(not e['traceable'] and e['kind']=='structural_contains' for e in view['edges'])
    disabled = build_navigation_snapshot('a.as', tmp_path, include_provider_artifact=True, atlas_config=analysis_config_from_dialect({'block_rules':[]}))
    assert atlas_graph_view(disabled)['source_revision'] != candidate['source_revision']
    assert snap['source_sha256'] == disabled['source_sha256']


@pytest.mark.parametrize('defect', ['duplicate','missing_parent','cycle','outside','roots'])
def test_bad_hierarchy_rejected(defect):
    tree = deepcopy(analyze_source('BEGIN X$END$').to_dict()['structural_ast'])
    if defect == 'duplicate': tree['nodes'].append(tree['nodes'][0])
    elif defect == 'missing_parent': tree['nodes'][1]['parent_id'] = 'missing'
    elif defect == 'cycle': tree['nodes'][0]['parent_id'] = tree['nodes'][1]['id']
    elif defect == 'outside': tree['nodes'][1]['span']['end']['offset'] += 100
    else: tree['root_ids'] = []
    with pytest.raises(ValueError): syntax_tree_graph_view(tree,relative_path='a.as',source_revision='rev')


def test_deep_and_large_hierarchy_has_no_fixed_node_or_depth_cap():
    depth = 5100
    parsed = parse_source('BEGIN$' * depth + 'END$' * depth)
    tree = build_hierarchy(parsed).to_dict()
    assert tree['summary']['complete_block_candidates'] == depth
    assert len(tree['nodes']) == depth * 7
    view = syntax_tree_graph_view(tree, relative_path='large.as', source_revision='local-test')
    assert len(view['nodes']) == depth * 7
    assert len(view['edges']) == len(view['nodes']) - 1
    assert max(n['position']['x'] for n in view['nodes']) > depth * 300
