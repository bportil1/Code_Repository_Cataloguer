"""Retained snapshots bind artifacts, not live execution or filesystem atomicity."""
from copy import deepcopy
import json
import sqlite3

import pytest

from code_analyzer import CodeAnalyzer
from code_analyzer.analysis_snapshot import build_analysis_snapshot, validate_analysis_snapshot
from code_analyzer.group_analysis import analyze_source_group, analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex, SourceIndexError


def request(root, language='python', **options):
    scope = resolve_source_scope(root, {'mode':'repository', 'language':language})
    return {'scope':scope['scope'], 'selection_id':scope['selection_id'], **options}


@pytest.mark.parametrize('language,filename,text,options', [
    ('python','main.py','def f():\n    return g()\n',{}),
    ('atlas','main.as','CALL A$END$',{'dialect':{'symbols':{'profile':'illustrative'}}}),
])
def test_exact_round_trip_and_repeat(tmp_path, monkeypatch, language, filename, text, options):
    (tmp_path/filename).write_text(text)
    index = SourceIndex(tmp_path)
    req = request(tmp_path, language, **options)
    result = analyze_and_index_group(index, req)
    assert result['source_index']['state'] == 'indexed'
    seal = validate_analysis_snapshot(result)
    assert seal['snapshot_id'] == result['source_index']['snapshot_id']
    assert not seal['atomic_snapshot']
    assert analyze_and_index_group(index, req) == result
    expected = {k:v for k,v in result.items() if k != 'source_index'}
    assert json.loads(json.dumps(expected)) == expected
    # Retained retrieval must not invoke any parser, even through the API.
    import code_analyzer.group_analysis as group
    def fail(*args, **kwargs): pytest.fail('Unexpected parse')
    monkeypatch.setattr(group, 'atlas_syntax_response', fail)
    monkeypatch.setattr(group, 'python_syntax_response', fail)
    loaded = CodeAnalyzer(tmp_path).load_analysis_snapshot(result['analysis_revision'])
    assert loaded['group'] == expected and loaded['integrity_verified']
    assert loaded['status']['state'] == 'current'
    assert 'group' not in index.load_group_snapshot(result['analysis_revision'], include_group=False)
    CodeAnalyzer(tmp_path).rebuild_source_index()
    assert index.load_group_snapshot(result['analysis_revision']) == loaded
    with sqlite3.connect(index.path) as conn:
        assert conn.execute('PRAGMA foreign_key_check').fetchall() == []


def test_revision_and_historical_source(tmp_path):
    file = tmp_path/'main.py'; file.write_text('a()\n')
    index = SourceIndex(tmp_path); req = request(tmp_path)
    old = analyze_and_index_group(index, req)
    file.write_text('b()\n')
    new = analyze_and_index_group(index, req)
    assert old['analysis_revision'] != new['analysis_revision']
    assert old['analysis_snapshot']['snapshot_id'] != new['analysis_snapshot']['snapshot_id']
    assert old['files'][0]['source_id'] == new['files'][0]['source_id']
    with pytest.raises(SourceIndexError, match='stale'):
        index.load_group_snapshot(old['analysis_revision'])
    retained = index.load_group_snapshot(old['analysis_revision'], allow_historical=True)
    assert retained['status']['state'] == 'stale'
    assert retained['group']['files'][0]['analysis']['source_view']['text'] == 'a()\n'
    listing = index.group_revisions()
    assert listing['total'] == 2
    assert {item['snapshot_id'] for item in listing['items']} == {old['analysis_snapshot']['snapshot_id'], new['analysis_snapshot']['snapshot_id']}


def test_revision_includes_provider_output_and_configuration(tmp_path, monkeypatch):
    import code_analyzer.group_analysis as group
    (tmp_path/'a.as').write_text('END$')
    req = request(tmp_path, 'atlas')
    original = analyze_source_group(tmp_path, req)
    assert original['analysis_revision'] != analyze_source_group(tmp_path, {**req,'dialect':{'profile':'semicolon'}})['analysis_revision']
    producer = group.atlas_syntax_response
    def amended(*args):
        response = producer(*args)
        response['snapshot']['diagnostics'].append({'code':'test-provider-change','message':'changed evidence'})
        return response
    monkeypatch.setattr(group, 'atlas_syntax_response', amended)
    revised = analyze_source_group(tmp_path, req)
    assert revised['files'][0]['source_sha256'] == original['files'][0]['source_sha256']
    assert revised['analysis_revision'] != original['analysis_revision']


def test_failed_and_stale_sources_are_not_lost(tmp_path):
    (tmp_path/'a.py').write_text('def broken(')
    (tmp_path/'b.py').write_bytes(b'# coding: no_such_encoding\n')
    index = SourceIndex(tmp_path)
    group = analyze_and_index_group(index, request(tmp_path))
    assert group['source_index']['state'] == 'indexed' and not group['complete']
    rev = group['analysis_revision']
    with pytest.raises(SourceIndexError, match='partial'): index.load_group_snapshot(rev)
    loaded = index.load_group_snapshot(rev, allow_historical=True)['group']
    assert loaded['files'][0]['analysis']['snapshot']['diagnostics']
    assert loaded['files'][1]['status'] == 'failed'
    assert loaded['files'][1]['error']


@pytest.mark.parametrize('tamper', ['part','missing','manifest','extra'])
def test_storage_integrity_rejects_modified_parts(tmp_path, tamper):
    (tmp_path/'a.py').write_text('pass\n')
    index = SourceIndex(tmp_path); group = analyze_and_index_group(index, request(tmp_path)); rev = group['analysis_revision']
    with sqlite3.connect(index.path) as conn:
        if tamper == 'part':
            conn.execute("UPDATE provider_snapshot_parts SET content_json='null' WHERE revision=? AND kind='file'", (rev,))
        elif tamper == 'missing':
            conn.execute("DELETE FROM provider_snapshot_parts WHERE revision=? AND kind='file'", (rev,))
        elif tamper == 'extra':
            conn.execute("INSERT INTO provider_snapshot_parts VALUES (?,'section','unexpected','null')", (rev,))
        else:
            conn.execute("UPDATE provider_snapshots SET manifest_json='{}' WHERE revision=?", (rev,))
    with pytest.raises(SourceIndexError, match='Invalid retained snapshot'):
        index.load_group_snapshot(rev, include_group=False)


def test_snapshot_change_cannot_overwrite_retained_revision(tmp_path):
    (tmp_path/'a.py').write_text('pass\n')
    index = SourceIndex(tmp_path); result = analyze_and_index_group(index, request(tmp_path)); rev = result['analysis_revision']
    initial = index.load_group_snapshot(rev)
    changed = deepcopy(result)
    changed['system_graph']['graph_view']['title'] = 'changed'
    with pytest.raises(SourceIndexError, match='differs'): index.record_group(changed)
    changed['analysis_snapshot'] = build_analysis_snapshot(changed)
    with pytest.raises(SourceIndexError, match='existing revision'): index.record_group(changed)
    assert index.load_group_snapshot(rev) == initial


def test_legacy_index_still_queryable(tmp_path):
    (tmp_path/'a.py').write_text('f()\n')
    index = SourceIndex(tmp_path); result = analyze_and_index_group(index, request(tmp_path)); rev = result['analysis_revision']
    with sqlite3.connect(index.path) as conn:
        conn.execute('DROP TABLE provider_snapshot_parts')
        conn.execute('DROP TABLE provider_snapshots')
    assert index.lookup_relationships(rev, kind='call')['total'] == 1
    assert index.group_revisions()['items'][0]['snapshot_id'] is None
    with pytest.raises(SourceIndexError, match='predates retained snapshots'): index.load_group_snapshot(rev)
    assert analyze_and_index_group(index, request(tmp_path))['source_index']['state'] == 'indexed'
    assert index.load_group_snapshot(rev)['integrity_verified']


def test_empty_snapshot_and_operational_status_not_hashed(tmp_path):
    index = SourceIndex(tmp_path); result = analyze_and_index_group(index, request(tmp_path))
    assert result['complete'] and not result['files']
    assert index.load_group_snapshot(result['analysis_revision'])['group']['files'] == []
    snapshot = result['analysis_snapshot']
    result['source_index'] = {'state':'failed','error':'unavailable'}
    assert validate_analysis_snapshot(result) == snapshot
    with pytest.raises(ValueError, match='boolean'): index.load_group_snapshot(result['analysis_revision'], allow_historical='true')


def test_index_freshness_metadata_must_match_retained_sources(tmp_path):
    from hashlib import sha256
    file = tmp_path/'a.py'; file.write_text('pass\n')
    index = SourceIndex(tmp_path); result = analyze_and_index_group(index, request(tmp_path)); rev = result['analysis_revision']
    file.write_text('x=1\n')
    with sqlite3.connect(index.path) as conn:
        conn.execute('UPDATE provider_files SET source_sha256=? WHERE revision=?', (sha256(file.read_bytes()).hexdigest(), rev))
    with pytest.raises(SourceIndexError, match='source inventory differs'):
        index.load_group_snapshot(rev, allow_historical=True)
