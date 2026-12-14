"""Cross-file links are revision-bound lexical evidence, never a verified linker."""
from copy import deepcopy
import json

import pytest

from code_analyzer import group_analysis as group
from code_analyzer.atlas_group_resolution import POLICY
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex, SourceIndexError

DIALECT = {'symbols': {'profile': 'illustrative', 'scope_policy': 'nearest_candidate'},
           'block_rules': [{'opener': 'BEGIN', 'closer': 'END'},
                           {'opener': 'PROCEDURE', 'closer': 'END PROCEDURE'}]}


def add(root, path, source):
    p = root / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(source, encoding='utf-8')


def request(root, scope=None, dialect=DIALECT, **settings):
    manifest = resolve_source_scope(root, scope or {'mode': 'repository', 'language': 'atlas'})
    return {'scope': manifest['scope'], 'selection_id': manifest['selection_id'], 'dialect': dialect, **settings}


def explicit(result):
    return [r for r in result['cross_file_candidates']['references']
            if r['reference']['recognition'] == 'opt_in_reference_introducer']


def cross_edges(result):
    return [e for e in result['graphs']['graph_view']['graph_view']['edges']
            if e['kind'] == 'candidate_cross_file_reference']


def test_unique_cross_file_evidence_and_unchanged_original_artifacts(tmp_path):
    add(tmp_path, 'main.as', 'CALL ALPHA$')
    add(tmp_path, 'nested/alpha.as', 'PROCEDURE alpha$END PROCEDURE$')
    req = request(tmp_path)
    result = group.analyze_source_group(tmp_path, req)
    disabled = group.analyze_source_group(tmp_path, {**req, 'cross_file_policy': 'disabled'})
    assert result['files'] == disabled['files']
    assert result['analysis_revision'] != disabled['analysis_revision']
    assert result == group.analyze_source_group(tmp_path, req)
    assert result['cross_file_resolution'] and not disabled['cross_file_resolution']
    assert result['cross_file_policy'] == POLICY
    [outcome] = explicit(result)
    assert outcome['status'] == 'unique_candidate' and outcome['local_resolution'] == 'unresolved'
    ref, [target] = outcome['reference'], outcome['targets']
    assert (ref['path'], target['path']) == ('main.as', 'nested/alpha.as')
    assert (ref['name'], target['name']) == ('ALPHA', 'alpha')
    assert ref['span']['start']['offset'] == 5 and target['span']['start']['offset'] == 10
    assert ref['source_sha256'] == result['files'][0]['source_sha256']
    assert outcome['semantic_status'] == 'unverified' and outcome['execution_semantics'] == 'unknown'
    [edge] = cross_edges(result)
    view = result['graphs']['graph_view']
    mapping = {r['id']: r for r in view['evidence']}
    assert mapping[edge['source']]['source_id'] == ref['source_id']
    assert mapping[edge['target']]['source_id'] == target['source_id']
    assert mapping[edge['id']]['cross_file_record']['target'] == target
    assert not edge['traceable'] and edge['presentation']['dashed']
    assert len(mapping) == len(view['graph_view']['nodes']) + len(view['graph_view']['edges'])
    assert view['graph_view']['display']['coverage']['total_edges'] == len(view['graph_view']['edges'])
    [dep] = result['cross_file_candidates']['file_dependencies']
    assert dep['candidate_edge_count'] == 1 and dep['outcomes'] == {'unique_candidate': 1}
    assert result['cross_file_candidates']['summary']['semantic_verified_count'] == 0
    # Contract is JSON-serializable, including evidence and file pair summaries.
    assert json.loads(json.dumps(result)) == result


def test_ambiguity_keeps_every_compatible_target_and_never_invents_edges(tmp_path):
    add(tmp_path, 'caller.as', 'CALL A$CALL missing$CALL wrongkind$')
    add(tmp_path, 'a.as', 'PROCEDURE A$END PROCEDURE$PROCEDURE A$END PROCEDURE$')
    add(tmp_path, 'b.as', 'PROCEDURE A$END PROCEDURE$TEST wrongkind$')
    result = group.analyze_source_group(tmp_path, request(tmp_path))
    by_name = {r['reference']['name']: r for r in explicit(result)}
    assert by_name['A']['status'] == 'ambiguous'
    assert len(by_name['A']['targets']) == 3
    assert by_name['missing']['status'] == by_name['wrongkind']['status'] == 'unresolved'
    assert len(cross_edges(result)) == 3
    assert {d['target_path']: d['candidate_edge_count'] for d in result['cross_file_candidates']['file_dependencies']} == {'a.as': 2, 'b.as': 1}


def test_local_precedence_and_nested_targets_are_not_exported(tmp_path):
    add(tmp_path, 'a.as', 'BEGIN$PROCEDURE hidden$END PROCEDURE$END$CALL hidden$CALL local$PROCEDURE local$END PROCEDURE$')
    add(tmp_path, 'b.as', 'PROCEDURE hidden$END PROCEDURE$PROCEDURE local$END PROCEDURE$BEGIN$PROCEDURE private$END PROCEDURE$END$')
    add(tmp_path, 'c.as', 'CALL private$')
    result = group.analyze_source_group(tmp_path, request(tmp_path))
    by_name = {r['reference']['name']: r for r in explicit(result)}
    assert by_name['hidden']['status'] == by_name['local']['status'] == 'local_candidates_present'
    assert by_name['hidden']['local_resolution'] == 'unresolved'  # hidden sibling scope must not fall back externally
    assert by_name['private']['status'] == 'unresolved'
    assert not cross_edges(result)


def test_scope_boundary_case_and_explicit_rule_opt_in(tmp_path):
    add(tmp_path, 'selected/a.as', 'CALL Alpha$')
    add(tmp_path, 'selected/b.as', 'PROCEDURE alpha$END PROCEDURE$')
    add(tmp_path, 'outside.as', 'PROCEDURE Alpha$END PROCEDURE$')
    scope = {'mode': 'recursive', 'language': 'atlas', 'directory': 'selected'}
    strict_case = deepcopy(DIALECT); strict_case['symbols']['case_sensitive'] = True
    result = group.analyze_source_group(tmp_path, request(tmp_path, scope, strict_case))
    assert explicit(result)[0]['status'] == 'unresolved' and not cross_edges(result)
    result = group.analyze_source_group(tmp_path, request(tmp_path, scope))
    assert explicit(result)[0]['targets'][0]['path'] == 'selected/b.as'
    default = group.analyze_source_group(tmp_path, request(tmp_path, scope, {}))
    assert not default['cross_file_resolution'] and default['cross_file_candidates'] is None
    with pytest.raises(ValueError, match='policy'):
        group.analyze_source_group(tmp_path, request(tmp_path, cross_file_policy='guess'))


def test_implicit_resource_and_lexical_hints_cannot_create_cross_file_edges(tmp_path):
    # Legacy operation hints remain candidates in their own file, not external links.
    add(tmp_path, 'a.as', 'MEASURE USING meter$')
    add(tmp_path, 'b.as', 'DECLARE RESOURCE meter$')
    dialect = {'symbols': {'declaration_heads': [{'kind': 'resource', 'head': 'DECLARE RESOURCE'}],
                           'reference_introducers': [{'kind': 'procedure', 'head': 'CALL'}]}}
    result = group.analyze_source_group(tmp_path, request(tmp_path, dialect=dialect))
    refs = result['cross_file_candidates']['references']
    assert refs and all(r['status'] == 'ineligible' for r in refs)
    assert not cross_edges(result)


def test_partial_coverage_retains_candidates_without_uniqueness_or_absence(tmp_path, monkeypatch):
    add(tmp_path, 'a.as', 'CALL A$CALL B$CALL C$')
    add(tmp_path, 'b.as', 'PROCEDURE A$END PROCEDURE$')
    add(tmp_path, 'c.as', 'PROCEDURE B$END PROCEDURE$')
    add(tmp_path, 'd.as', 'END$')
    req = request(tmp_path)
    original = group.atlas_syntax_response
    def modified(path, root, config):
        if path == 'd.as':
            add(root, 'c.as', 'END$')  # invalidate B declaration after parsing
            raise ValueError('unreadable source')
        return original(path, root, config)
    monkeypatch.setattr(group, 'atlas_syntax_response', modified)
    result = group.analyze_source_group(tmp_path, req)
    assert result['counts'] == {'analyzed': 2, 'stale': 1, 'failed': 1}
    cross = result['cross_file_candidates']; assert cross['coverage'] == 'partial'
    assert cross['summary']['unique_candidate'] == cross['summary']['unresolved'] == 0
    assert [r['status'] for r in explicit(result)] == ['partial_candidates', 'partial_unresolved', 'partial_unresolved']
    assert len(cross_edges(result)) == 1


def test_index_persists_reference_outcomes_and_cross_file_edge_evidence(tmp_path):
    add(tmp_path, 'a.as', 'CALL A$CALL B$')
    add(tmp_path, 'b.as', 'PROCEDURE A$END PROCEDURE$')
    index = SourceIndex(tmp_path)
    result = group.analyze_and_index_group(index, request(tmp_path))
    assert result['source_index']['state'] == 'indexed'
    rev = result['analysis_revision']
    [edge] = index.lookup_group(rev, collection='edges', lens='graph_view', kind='candidate_cross_file_reference')['items']
    assert edge['evidence']['provider_record']['target']['path'] == 'b.as'
    assert edge['evidence']['provider_record']['reference']['path'] == 'a.as'
    refs = index.lookup_group(rev, lens='graph_view', kind='reference_candidate')['items']
    by_name = {r['name']: r['evidence']['cross_file_resolution'] for r in refs}
    assert by_name['A']['status'] == 'unique_candidate' and by_name['B']['status'] == 'unresolved'
    [meta] = index.group_revisions()['items']
    assert meta['configuration']['cross_file_policy'] == POLICY
    add(tmp_path, 'b.as', 'PROCEDURE C$END PROCEDURE$')
    with pytest.raises(SourceIndexError, match='stale'):
        index.lookup_group(rev, collection='edges', kind='candidate_cross_file_reference')
    assert index.lookup_group(rev, collection='edges', kind='candidate_cross_file_reference', allow_historical=True)['total'] == 1


def test_cross_file_candidate_count_unbounded(tmp_path):
    n = 5101
    add(tmp_path, 'a.as', ''.join(f'CALL p{i}$' for i in range(n)))
    add(tmp_path, 'b.as', ''.join(f'PROCEDURE p{i}$END PROCEDURE$' for i in range(n)))
    result = group.analyze_source_group(tmp_path, request(tmp_path))
    assert result['cross_file_candidates']['summary']['unique_candidate'] == n
    assert len(cross_edges(result)) == n
