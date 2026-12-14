"""Portable export is lossless, verified, explicit and revision scoped."""
import csv
import hashlib
import io
import json
import runpy
import sqlite3
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from code_analyzer import CodeAnalyzer
from code_analyzer.analysis_snapshot import validate_analysis_snapshot
from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex, SourceIndexError
from code_analyzer.structured_export import export_group


def build(root, language='python', *, large=False, partial=False):
    if language == 'python':
        (root/'a.py').write_text('def f():\n    return g("é")\n' if not large else 'x=1\n' * 1101, encoding='utf-8')
        (root/'b.py').write_bytes(b'\xff' if partial else b'def invalid(')
        options = {}
    else:
        (root/'a.as').write_text('CALL A$ CALL MISSING$')
        (root/'b.as').write_text('PROCEDURE A$')
        (root/'c.as').write_text('PROCEDURE A$')
        options = {'dialect': {'symbols': {'profile': 'illustrative'}}}
    scope = resolve_source_scope(root, {'mode':'repository','language':language})
    index = SourceIndex(root)
    group = analyze_and_index_group(index, {'scope':scope['scope'], 'selection_id':scope['selection_id'], **options})
    assert group['source_index']['state'] == 'indexed'
    return index, group


def export(index, group, **options):
    buffer = io.BytesIO()
    manifest = export_group(index, group['analysis_revision'], buffer,
                            snapshot_id=group['analysis_snapshot']['snapshot_id'], **options)
    return manifest, zipfile.ZipFile(buffer)


def read_lines(archive, name):
    return [json.loads(line) for line in archive.read(name).splitlines()]


def check_manifest(manifest, archive):
    assert json.loads(archive.read('manifest.json')) == manifest
    assert manifest['schema'] == 'code-analyzer.structured-export@1'
    assert manifest['index_consistent'] and manifest['integrity_verified']
    assert manifest['source_text_included'] and not manifest['atomic_snapshot']
    assert archive.testzip() is None
    assert set(archive.namelist()) == {'manifest.json', *(entry['path'] for entry in manifest['entries'])}
    for entry in manifest['entries']:
        raw = archive.read(entry['path'])
        assert len(raw) == entry['bytes']
        assert hashlib.sha256(raw).hexdigest() == entry['sha256']
        if entry['format'] == 'jsonl':
            assert len(raw.splitlines()) == entry['records']
        elif entry['format'] == 'csv':
            reader = csv.DictReader(io.StringIO(raw.decode('utf-8')))
            assert reader.fieldnames == entry['columns']
            assert len(list(reader)) == entry['records']


@pytest.mark.parametrize('language',['python','atlas'])
def test_full_roundtrip_and_relational_tables(tmp_path, language):
    index, group = build(tmp_path, language)
    manifest, archive = export(index, group)
    with archive:
        check_manifest(manifest, archive)
        snapshot = json.loads(archive.read('snapshot.json'))
        assert snapshot == {k:v for k,v in group.items() if k != 'source_index'}
        assert validate_analysis_snapshot(snapshot)['snapshot_id'] == manifest['snapshot_id']
        assert json.loads(archive.read('source_manifest.json')) == group['manifest']
        assert read_lines(archive,'sources.jsonl') == [{k:v for k,v in r.items() if k != 'analysis'} for r in group['files']]
        graphs = {'system':group['system_graph'], **group['graphs']}
        for collection in ('nodes','edges'):
            rows = read_lines(archive,f'graph_{collection}.jsonl')
            assert len(rows) == sum(len(e['graph_view'][collection]) for e in graphs.values())
            assert {(r['lens'],r['id']) for r in rows} == {(lens,r['id']) for lens,e in graphs.items() for r in e['graph_view'][collection]}
            for lens, entry in graphs.items():
                actual = [r for r in rows if r['lens'] == lens]
                assert [r['record'] for r in actual] == entry['graph_view'][collection]
                mapping = {m['id']:m for m in entry['evidence']}
                assert all(r['evidence'] == mapping[r['id']] for r in actual)
        records = group['relationship_evidence']['records']
        assert read_lines(archive,'relationships.jsonl') == records
        assert read_lines(archive,'relationship_targets.jsonl') == [
            {'relationship_id':r['id'],'ordinal':i,'target':t} for r in records for i,t in enumerate(r['targets'])]
        assert read_lines(archive,'relationship_facets.jsonl') == [
            {'relationship_id':r['id'],'facet':f} for r in records for f in sorted(set(r['facets']))]
        audit = index.audit_group_snapshot(group['analysis_revision'],snapshot_id=manifest['snapshot_id'])
        assert json.loads(archive.read('metrics.json')) == audit['metrics']
        assert read_lines(archive,'diagnostics.jsonl') == audit['diagnostics']['items']
        file_metrics = list(csv.DictReader(io.StringIO(archive.read('file_metrics.csv').decode())))
        assert [r['source_id'] for r in file_metrics] == [r['source_id'] for r in group['files']]
        if language == 'python':
            assert all(r['graph_view_nodes'] == '' for r in file_metrics)
        else:
            assert any(len(r['targets']) == 2 and r['status'] == 'ambiguous' for r in records)
            assert any(not r['targets'] for r in records)
            assert all(r['control_flow_view_nodes'] == '' for r in file_metrics)


def test_stale_source_requires_opt_in_and_retains_original_source(tmp_path):
    index, group = build(tmp_path)
    (tmp_path/'a.py').write_text('replacement=1')
    with pytest.raises(SourceIndexError,match='historical'):
        export(index, group)
    manifest, archive = export(index, group,allow_historical=True)
    with archive:
        assert manifest['status']['state'] == 'stale'
        assert json.loads(archive.read('snapshot.json'))['files'][0]['analysis']['source_view']['text'] == group['files'][0]['analysis']['source_view']['text']


def test_partial_export_uses_blank_metrics_not_false_zero(tmp_path):
    index, group = build(tmp_path,partial=True)
    assert not group['complete']
    with pytest.raises(SourceIndexError):
        export(index,group)
    manifest, archive = export(index,group,allow_historical=True)
    with archive:
        assert manifest['status']['state'] == 'partial'
        rows = list(csv.DictReader(io.StringIO(archive.read('file_metrics.csv').decode())))
        failed = next(r for r in rows if r['file_status'] == 'failed')
        assert all(v == '' for k,v in failed.items() if k.endswith(('_nodes','_edges','_count')))


@pytest.mark.parametrize('tamper', ['snapshot','index','identity'])
def test_reject_before_writing_any_bytes(tmp_path, tamper):
    index,group = build(tmp_path)
    snapshot_id = group['analysis_snapshot']['snapshot_id']
    if tamper == 'identity':
        snapshot_id = '0'*64
    else:
        with sqlite3.connect(index.path) as conn:
            if tamper == 'snapshot':
                conn.execute("UPDATE provider_snapshot_parts SET content_json='null' WHERE kind='file'")
            else:
                conn.execute("UPDATE provider_nodes SET name='changed'")
    stream = io.BytesIO()
    with pytest.raises(SourceIndexError):
        export_group(index,group['analysis_revision'],stream,snapshot_id=snapshot_id)
    assert not stream.getvalue()


def test_complete_large_export_and_api(tmp_path):
    index,group = build(tmp_path,large=True)
    buffer = io.BytesIO()
    manifest = CodeAnalyzer(tmp_path).export_analysis_snapshot(group['analysis_revision'],buffer,snapshot_id=group['analysis_snapshot']['snapshot_id'])
    with zipfile.ZipFile(buffer) as archive:
        check_manifest(manifest,archive)
        nodes = read_lines(archive,'graph_nodes.jsonl')
        assert len(nodes) > 5100
        assert nodes[-1]['id'] == group['graphs'][nodes[-1]['lens']]['graph_view']['nodes'][-1]['id']


def test_route_local_attachment_and_rejects_output_paths(tmp_path,monkeypatch):
    index,group = build(tmp_path)
    routes = {}
    class App:
        def post(self,url): return lambda fn: routes.setdefault(url,fn)
    class Response:
        def __init__(self,file,**kwargs):
            self.file,self.kwargs,self.headers,self.callbacks = file,kwargs,{},[]
        def call_on_close(self,fn): self.callbacks.append(fn)
    data = {'revision':group['analysis_revision'],'snapshot_id':group['analysis_snapshot']['snapshot_id']}
    monkeypatch.setitem(sys.modules,'flask',SimpleNamespace(request=SimpleNamespace(get_json=lambda **kw:data),jsonify=lambda x:x,send_file=Response))
    register = runpy.run_path(str(Path(__file__).parents[1]/'code_analyzer/web/source_scope_routes.py'))['register_source_scope_routes']
    register(App(),SimpleNamespace(project_root=tmp_path))
    route = routes['/api/source-scope/export']
    response = route()
    assert response.kwargs['as_attachment'] and response.kwargs['mimetype'] == 'application/zip'
    assert response.headers['X-Code-Analysis-Snapshot'] == data['snapshot_id']
    assert response.headers['Cache-Control'] == 'no-store'
    with zipfile.ZipFile(response.file) as archive:
        assert archive.testzip() is None
    for callback in response.callbacks: callback()
    assert response.file.closed
    data['output_path'] = '/some/path'
    assert route()[1] == 400
    del data['output_path']; data['snapshot_id'] = '0'*64
    assert route()[1] == 409
