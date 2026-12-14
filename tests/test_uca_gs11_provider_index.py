"""Provider evidence is revision-bound and coexists with the legacy catalog."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import os
import runpy
import shutil
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from code_analyzer import CodeAnalyzer, group_analysis as group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.language_providers._atlas_engine.semantics import SymbolConfig
from code_analyzer.source_index import SourceIndex, SourceIndexError


def add(root, path, text):
    f = root / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding='utf-8')


def request(root, language='atlas', **options):
    manifest = resolve_source_scope(root, {'mode': 'repository', 'language': language}, **options)
    return {'scope': manifest['scope'], 'selection_id': manifest['selection_id']}


def build(root, language='atlas', **options):
    return group.analyze_source_group(root, request(root, language, **options), **options)


def test_same_database_and_independent_catalog_rebuild(tmp_path):
    add(tmp_path, 'a.as', 'BEGIN$ MEASURE VOLTAGE$ END$')
    add(tmp_path, 'b.as', 'BEGIN$ END$')
    add(tmp_path, 'main.py', 'def helper():\n    return 1\n')
    analyzer = CodeAnalyzer(tmp_path)
    index = SourceIndex(tmp_path)
    assert index.group_revisions()['total'] == 0
    result = analyzer.analyze_group(request(tmp_path))
    rev = result['analysis_revision']
    assert result['source_index']['state'] == 'indexed'
    assert index.status()['state'] == 'missing'  # provider-only DB
    assert index.group_status(rev)['state'] == 'current'
    assert analyzer.lookup_symbols(text='helper')['total'] == 1
    assert analyzer.group_index_status(rev)['state'] == 'current'
    inode = index.path.stat().st_ino
    add(tmp_path, 'main.py', 'def different():\n    return 2\n')
    assert analyzer.lookup_symbols(text='different')['total'] == 1
    assert index.path.stat().st_ino == inode
    assert index.group_status(rev)['state'] == 'current'
    python = analyzer.analyze_group(request(tmp_path, 'python'))
    assert index.group_revisions()['total'] == 2
    assert analyzer.lookup_group_evidence(python['analysis_revision'], lens='ast_graph_view', kind='FunctionDef')['total'] == 1
    assert index.group_status(rev)['state'] == 'current'
    assert sorted(p.name for p in index.path.parent.glob('*source_index*')) == ['source_index.sqlite3']
    with sqlite3.connect(index.path) as conn:
        assert conn.execute('PRAGMA foreign_key_check').fetchall() == []


def test_complete_lens_records_and_evidence(tmp_path):
    add(tmp_path, 'a.as', 'BEGIN$ MEASURE VOLTAGE$ END$')
    add(tmp_path, 'b.as', 'BEGIN$ MEASURE CURRENT$ END$')
    result = build(tmp_path); index = SourceIndex(tmp_path)
    counts = index.record_group(result); rev = result['analysis_revision']
    assert counts == index.record_group(result)
    assert index.group_revisions()['total'] == 1
    for lens, entry in result['graphs'].items():
        for collection in ('nodes', 'edges'):
            actual = index.lookup_group(rev, collection=collection, lens=lens, limit=10000)
            assert {r['id'] for r in actual['items']} == {r['id'] for r in entry['graph_view'][collection]}
    records = index.lookup_group(rev, lens='graph_view', local_id='stmt-000001')['items']
    assert len(records) == 2 and len({r['id'] for r in records}) == 2
    assert all(r['evidence']['provider_record']['span']['start']['line'] == 1 for r in records)
    selected = index.lookup_group(rev, lens='graph_view', path='a.as', line=1, kind='statement')['items']
    assert len(selected) == 3
    one = index.lookup_group(rev, lens='graph_view', record_id=selected[0]['id'])['items'][0]
    assert one == selected[0]
    edges = index.lookup_group(rev, collection='edges', lens='graph_view', source_id=selected[0]['id'])['items']
    assert edges and all(e['source_node'] == selected[0]['id'] for e in edges)
    assert all(e['evidence']['traceable'] is False for e in edges)
    files = index.lookup_group(rev, collection='files')['items']
    assert len(files) == 2 and all(f['configuration'] and f['source_sha256'] for f in files)
    assert index.lookup_group(rev, language='python')['total'] == 0
    assert index.lookup_group(rev, text='%')['total'] == 0
    with pytest.raises(ValueError): index.lookup_group(rev, collection='files', lens='graph_view')
    with pytest.raises(ValueError): index.lookup_group(rev, line=1)
    with pytest.raises(ValueError): index.lookup_group(rev, collection='nodes; DROP TABLE provider_nodes')


def test_candidate_declaration_and_reference_details_retained(tmp_path, monkeypatch):
    add(tmp_path, 'a.as', 'DECLARE ALPHA$ CALL ALPHA$')
    old = group.analysis_config_from_dialect
    monkeypatch.setattr(group, 'analysis_config_from_dialect', lambda dialect: replace(old(dialect), symbols=SymbolConfig(
        declaration_heads=(('procedure', 'DECLARE'),), reference_introducers=(('procedure', 'CALL'),))))
    result = build(tmp_path); index = SourceIndex(tmp_path); index.record_group(result)
    rev = result['analysis_revision']
    sym = index.lookup_group(rev, lens='graph_view', kind='symbol_candidate', text='ALPHA')['items'][0]
    ref = index.lookup_group(rev, lens='graph_view', kind='reference_candidate', text='ALPHA')['items'][0]
    assert sym['evidence']['candidate_detail']['kind'] == 'procedure'
    assert ref['evidence']['candidate_detail']['target_symbol_ids'] == [sym['local_id']]
    assert ref['evidence']['candidate_detail']['semantic_status'] == 'unverified'


def test_same_stat_change_and_scope_change_reject_current_queries(tmp_path):
    add(tmp_path, 'a.as', 'END$')
    result = build(tmp_path); index = SourceIndex(tmp_path); index.record_group(result); rev = result['analysis_revision']
    path = tmp_path / 'a.as'; stat = path.stat()
    path.write_text('RUN$'); os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert index.group_status(rev)['reason'] == 'source_revision_changed'
    with pytest.raises(SourceIndexError, match='stale'): index.lookup_group(rev)
    historical = index.lookup_group(rev, allow_historical=True)
    assert historical['status']['state'] == 'stale' and historical['total'] > 0
    next_result = build(tmp_path); index.record_group(next_result)
    assert next_result['analysis_revision'] != rev and index.group_revisions()['total'] == 2
    add(tmp_path, 'b.as', 'END$')
    assert index.group_status(next_result['analysis_revision'])['reason'] == 'scope_membership_changed'


def test_scan_options_bound_even_if_membership_unchanged(tmp_path):
    add(tmp_path, 'a.as', 'END$')
    first = build(tmp_path); second = build(tmp_path, use_gitignore=False)
    assert first['manifest'] == second['manifest']
    assert first['analysis_revision'] != second['analysis_revision']
    left = SourceIndex(tmp_path); right = SourceIndex(tmp_path, use_gitignore=False)
    left.record_group(first); right.record_group(second)
    assert left.group_status(first['analysis_revision'])['state'] == 'current'
    assert right.group_status(first['analysis_revision'])['reason'] == 'scan_options_changed'
    assert left.group_status(second['analysis_revision'])['reason'] == 'scan_options_changed'
    with pytest.raises(SourceIndexError, match='scan options'): left.record_group(second)


def test_partial_and_empty_scopes(tmp_path, monkeypatch):
    add(tmp_path, 'a.as', 'END$'); add(tmp_path, 'b.as', 'END$')
    parse = group.atlas_syntax_response
    def fail(path, root, config):
        if path == 'b.as': raise ValueError('fixture parser failure')
        return parse(path, root, config)
    monkeypatch.setattr(group, 'atlas_syntax_response', fail)
    result = build(tmp_path); index = SourceIndex(tmp_path); index.record_group(result); rev = result['analysis_revision']
    assert index.group_status(rev)['state'] == 'partial'
    with pytest.raises(SourceIndexError, match='partial'): index.lookup_group(rev)
    files = index.lookup_group(rev, collection='files', allow_historical=True)['items']
    assert [(f['path'], f['status']) for f in files] == [('a.as','analyzed'),('b.as','failed')]
    assert files[1]['error'] == 'fixture parser failure'
    empty = build(tmp_path, 'python'); index.record_group(empty)
    assert index.group_status(empty['analysis_revision'])['state'] == 'current'
    assert index.lookup_group(empty['analysis_revision'])['total'] == 0


def test_failed_write_rolls_back_and_preserves_catalog(tmp_path):
    add(tmp_path, 'a.as', 'END$'); add(tmp_path, 'main.py', 'def old():\n    pass\n')
    analyzer = CodeAnalyzer(tmp_path); analyzer.rebuild_source_index()
    index = SourceIndex(tmp_path); result = build(tmp_path); index.record_group(result); rev = result['analysis_revision']
    original = index.lookup_group(rev, limit=10000)
    corrupt = deepcopy(result)
    corrupt['graphs']['ast_graph_view']['graph_view']['edges'][0]['target'] = 'missing endpoint'
    with pytest.raises(SourceIndexError, match='write failed'): index.record_group(corrupt)
    assert original == index.lookup_group(rev, limit=10000)
    assert analyzer.lookup_symbols(text='old')['total'] == 1


def test_concurrent_group_and_catalog_writers_preserve_all_tables(tmp_path):
    add(tmp_path, 'a.as', 'END$'); add(tmp_path, 'main.py', 'def old():\n    pass\n')
    atlas = build(tmp_path); python = build(tmp_path, 'python')
    def record(result): return SourceIndex(tmp_path).record_group(result)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(record, atlas), pool.submit(record, python),
                pool.submit(lambda: CodeAnalyzer(tmp_path).rebuild_source_index())]
        for job in jobs: job.result()
    index = SourceIndex(tmp_path)
    assert index.group_revisions()['total'] == 2 and index.status()['state'] == 'current'


def test_copied_database_and_symlink_index_not_accessible(tmp_path):
    first = tmp_path / 'first'; second = tmp_path / 'second'
    add(first, 'a.as', 'END$'); add(second, 'a.as', 'END$')
    result = build(first); left = SourceIndex(first); left.record_group(result)
    right = SourceIndex(second); right.path.parent.mkdir()
    shutil.copyfile(left.path, right.path)
    assert right.group_revisions()['total'] == 0
    with pytest.raises(SourceIndexError, match='identity mismatch'): right.group_status(result['analysis_revision'])
    with pytest.raises(SourceIndexError, match='different repository'): right.record_group(result)
    right.path.unlink(); right.path.symlink_to(left.path)
    with pytest.raises(SourceIndexError, match='symlink'): right.record_group(build(second))
    with pytest.raises(SourceIndexError, match='symlink'): right.group_revisions()


def test_large_index_pagination_is_not_a_processing_limit(tmp_path):
    add(tmp_path, 'a.as', 'END$\n' * 5101)
    result = build(tmp_path); index = SourceIndex(tmp_path); index.record_group(result); rev = result['analysis_revision']
    q = dict(lens='source_sequence_view', kind='statement')
    assert index.lookup_group(rev, **q, limit=6000)['total'] == 5101
    assert len(index.lookup_group(rev, **q, limit=6000)['items']) == 5101
    assert len(index.lookup_group(rev, **q, limit=100, offset=5100)['items']) == 1


def test_group_index_route_and_persistence_failure(tmp_path, monkeypatch):
    add(tmp_path, 'a.as', 'END$')
    routes = {}
    class App:
        def post(self, url): return lambda fn: routes.setdefault(url, fn)
    data = [request(tmp_path)]
    monkeypatch.setitem(sys.modules, 'flask', SimpleNamespace(
        request=SimpleNamespace(get_json=lambda **kw: data[0]), jsonify=lambda x:x))
    register = runpy.run_path(str(Path(__file__).parents[1] / 'code_analyzer/web/source_scope_routes.py'))['register_source_scope_routes']
    register(App(), SimpleNamespace(project_root=tmp_path), extra_excludes=None)
    analyze = routes['/api/source-scope/analyze']; query = routes['/api/source-index/group-query']
    result = analyze(); assert result['source_index']['state'] == 'indexed'
    data[0] = {'revision': result['analysis_revision'], 'collection': 'files'}
    assert query()['total'] == 1
    data[0] = {'action':'relationships', 'revision':result['analysis_revision']}; assert query()['schema'] == 'code-analyzer.relationship-evidence@1'
    data[0] = {'action':'traverse', 'revision':result['analysis_revision'], 'operation':'cycles'}
    assert query()['schema'] == 'code-analyzer.relationship-traversal@1' and query()['total'] == 0
    data[0] = {'action':'revisions'}; assert query()['total'] == 1
    data[0] = {'action':'status', 'revision':result['analysis_revision']}; assert query()['state'] == 'current'
    data[0] = {'action':'snapshot', 'revision':result['analysis_revision'], 'include_group':False}
    assert query()['analysis_snapshot'] == result['analysis_snapshot'] and query()['integrity_verified']
    assert 'group' not in query()
    data[0] = {'action':'audit', 'revision':result['analysis_revision'], 'snapshot_id':result['analysis_snapshot']['snapshot_id']}
    assert query()['index_consistent']
    data[0]['snapshot_id'] = '0'*64; assert query()[1] == 409
    data[0] = {'action':'unknown'}; assert query()[1] == 400
    data[0] = request(tmp_path)
    def unavailable(*args): raise SourceIndexError('index unavailable')
    monkeypatch.setattr(SourceIndex, 'record_group', unavailable)
    result = analyze(); assert result['source_index']['state'] == 'failed' and result['complete']


def test_index_sidecar_symlink_and_owner_permissions(tmp_path):
    add(tmp_path, 'a.as', 'END$')
    index = SourceIndex(tmp_path); result = build(tmp_path); index.record_group(result)
    if os.name == 'posix':
        assert index.path.stat().st_mode & 0o077 == 0
    other = tmp_path / 'other'; other.write_bytes(b'unchanged')
    sidecar = Path(str(index.path) + '-journal'); sidecar.symlink_to(other)
    with pytest.raises(SourceIndexError, match='symlink'): index.record_group(result)
    with pytest.raises(SourceIndexError, match='symlink'): index.group_status(result['analysis_revision'])
    assert other.read_bytes() == b'unchanged'
