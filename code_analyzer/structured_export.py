"""Portable, local, lossless group export; no dependency on a consuming application.

The complete sealed snapshot is authoritative. JSON Lines tables are derived
views, not new semantic analyses. CSV metrics are numeric summaries joined by
source identity. The caller owns the binary output stream.
"""
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter

from .provider_index import _revision, _load_snapshot, _audit_loaded_snapshot

SCHEMA = 'code-analyzer.structured-export@1'
LENSES = ('ast_graph_view', 'source_sequence_view', 'graph_view', 'control_flow_view')
_ENCODER = json.JSONEncoder(ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _json_chunks(value):
    # Batch writes without imposing a size limit on the document.
    buffer = bytearray()
    for chunk in _ENCODER.iterencode(value):
        buffer.extend(chunk.encode('ascii'))
        if len(buffer) >= 65536:
            yield bytes(buffer)
            buffer.clear()
    buffer.extend(b'\n')
    yield bytes(buffer)


def _graph_records(group, collection):
    for lens, entry in [('system', group['system_graph']), *sorted(group['graphs'].items())]:
        mappings = {m['id']: m for m in entry['evidence']}
        for record in entry['graph_view'][collection]:
            yield {'lens': lens, 'id': record['id'], 'record': record,
                   'evidence': mappings[record['id']]}


def _sources(group):
    for row in group['files']:
        yield {k: v for k, v in row.items() if k != 'analysis'}


def _diagnostics(group):
    for row in group['files']:
        artifact = row.get('analysis', {}).get('snapshot', {}).get('provider_artifact', {})
        for ordinal, detail in enumerate(artifact.get('diagnostics', [])):
            yield {'source_id': row['source_id'], 'path': row['path'],
                   'source_sha256': row.get('source_sha256'), 'file_status': row['status'],
                   'ordinal': ordinal, 'diagnostic': detail}


def _comment_inventory(group):
    """Coverage of retained ATLAS comment candidates, including unavailable files."""
    for row in group['files']:
        if not row['path'].lower().endswith('.as'):
            continue
        artifact = row.get('analysis', {}).get('snapshot', {}).get('provider_artifact', {})
        view = artifact.get('comment_export_records', artifact.get('standard_comment_records', artifact.get('comment_candidates')))
        records = view.get('records') if isinstance(view, dict) else None
        yield {'source_id': row['source_id'], 'path': row['path'],
               'status': 'available' if isinstance(records, list) else 'unavailable',
               'count': len(records) if isinstance(records, list) else None}


def _comments(group):
    for row in group['files']:
        if not row['path'].lower().endswith('.as'):
            continue
        artifact = row.get('analysis', {}).get('snapshot', {}).get('provider_artifact', {})
        view = artifact.get('comment_export_records', artifact.get('standard_comment_records', artifact.get('comment_candidates')))
        if not isinstance(view, dict) or not isinstance(view.get('records'), list):
            continue
        for ordinal, record in enumerate(view['records']):
            yield {'source_id': row['source_id'], 'path': row['path'],
                   'source_sha256': row.get('source_sha256'), 'ordinal': ordinal, 'comment': record}


def _file_metrics(group):
    records = group['relationship_evidence']['records']
    counts = Counter(r['source']['source_id'] for r in records)
    for row in group['files']:
        analysis = row.get('analysis', {})
        available = row['status'] == 'analyzed'
        artifact = analysis.get('snapshot', {}).get('provider_artifact', {})
        values = [row['source_id'], row['language'], row['status'],
                  counts[row['source_id']] if available else None,
                  len(artifact.get('diagnostics', [])) if available else None]
        for lens in LENSES:
            view = analysis.get(lens) if available else None
            values.extend((len(view['nodes']), len(view['edges'])) if view is not None else (None, None))
        yield values


def _verified_group(index, revision, snapshot_id, allow_historical):
    revision = _revision(revision)
    _revision(snapshot_id)
    if type(allow_historical) is not bool:
        raise ValueError('Historical flag must be boolean')
    with index._read() as conn:
        loaded = _load_snapshot(index, conn, revision, allow_historical=allow_historical)
        audit = _audit_loaded_snapshot(index, conn, loaded, snapshot_id=snapshot_id, diagnostic_limit=0)
    return loaded['group'], audit


CANONICAL_SCHEMA = 'code-analyzer.canonical-export@1'


def export_canonical_group(index, revision, destination, *, snapshot_id, allow_historical=False):
    """Write the authoritative retained group as canonical JSON to a binary stream."""
    from .analysis_snapshot import content_digest
    group, audit = _verified_group(index, revision, snapshot_id, allow_historical)
    envelope = {'schema': CANONICAL_SCHEMA, 'snapshot_sha256': content_digest(group),
                'verification': {'status': audit['status'], 'index_consistent': True,
                                 'checked_rows': audit['checked_rows'], 'atomic_snapshot': False},
                'source_text_included': True, 'snapshot': group}
    for chunk in _json_chunks(envelope):
        destination.write(chunk)
    return {key: envelope[key] for key in ('schema', 'snapshot_sha256', 'verification')}


def validate_canonical_export(envelope):
    """Check portable content integrity and snapshot identity without a repository.

    Digests detect changes and do not authenticate the exporter or live source.
    """
    from .analysis_snapshot import content_digest, validate_analysis_snapshot
    if not isinstance(envelope, dict) or envelope.get('schema') != CANONICAL_SCHEMA:
        raise ValueError('Unsupported canonical export schema')
    group = envelope.get('snapshot')
    if not isinstance(group, dict) or content_digest(group) != envelope.get('snapshot_sha256'):
        raise ValueError('Canonical snapshot digest mismatch')
    return validate_analysis_snapshot(group)


def export_group(index, revision, destination, *, snapshot_id, allow_historical=False):
    """Write a ZIP to a binary stream after checking the full retained index.

    No user-supplied output path is accepted by the HTTP API. An output stream
    failure may leave an incomplete archive; callers must discard it on error.
    Freshness is checked sequentially at export time, not continuously.
    """
    group, audit = _verified_group(index, revision, snapshot_id, allow_historical)
    revision = group['analysis_revision']
    records = group['relationship_evidence']['records']
    provenance = {'schema': SCHEMA, 'analysis_revision': revision, 'snapshot_id': snapshot_id,
                  'repository_id': group['repository_id'], 'selection_id': group['manifest']['selection_id'],
                  'status': audit['status'], 'complete': group['complete'], 'atomic_snapshot': False,
                  'integrity_verified': True, 'index_consistent': True, 'checked_rows': audit['checked_rows'],
                  'source_text_included': True, 'scope': group['manifest']['scope'],
                  'encoding': 'UTF-8', 'csv_null': '', 'entries': [],
                  'limitations': ['Source freshness was checked sequentially, not atomically.',
                      'Candidate and partial static relationships are not verified execution or runtime binding.',
                      'File metrics use local graph views; missing models and unavailable files have blank metrics.',
                      'The archive contains private source text and analytical evidence.']}
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
        def entry(name, fmt, chunks, *, rows=None, columns=None):
            digest = hashlib.sha256()
            size = 0
            with archive.open(name, 'w', force_zip64=True) as writer:
                for chunk in chunks:
                    writer.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            info = {'path': name, 'format': fmt, 'sha256': digest.hexdigest(), 'bytes': size}
            if rows is not None:
                info['records'] = rows()
            if columns is not None:
                info['columns'] = columns
            provenance['entries'].append(info)

        def json_entry(name, value):
            entry(name, 'json', _json_chunks(value))

        def jsonl(name, iterable):
            count = 0
            def chunks():
                nonlocal count
                for row in iterable:
                    yield (_ENCODER.encode(row) + "\n").encode("ascii")
                    count += 1
            entry(name, 'jsonl', chunks(), rows=lambda: count)

        def csv_entry(name, columns, iterable):
            count = 0
            buffer = io.StringIO(newline='')
            writer = csv.writer(buffer, lineterminator='\r\n')
            def chunks():
                nonlocal count
                for ordinal, row in enumerate(_with_header(columns, iterable)):
                    writer.writerow(row)
                    yield buffer.getvalue().encode('utf-8')
                    buffer.seek(0)
                    buffer.truncate(0)
                    if ordinal:
                        count += 1
            entry(name, 'csv', chunks(), rows=lambda: count, columns=columns)

        json_entry('snapshot.json', group)
        json_entry('source_manifest.json', group['manifest'])
        json_entry('metrics.json', audit['metrics'])
        jsonl('sources.jsonl', _sources(group))
        jsonl('graph_nodes.jsonl', _graph_records(group, 'nodes'))
        jsonl('graph_edges.jsonl', _graph_records(group, 'edges'))
        jsonl('relationships.jsonl', records)
        jsonl('relationship_targets.jsonl', ({'relationship_id': r['id'], 'ordinal': ordinal, 'target': target}
              for r in records for ordinal, target in enumerate(r['targets'])))
        jsonl('relationship_facets.jsonl', ({'relationship_id': r['id'], 'facet': facet}
              for r in records for facet in sorted(set(r['facets']))))
        jsonl('diagnostics.jsonl', _diagnostics(group))
        jsonl('comments.jsonl', _comments(group))
        provenance['comment_coverage'] = list(_comment_inventory(group))
        csv_entry('file_metrics.csv', ['source_id', 'language', 'file_status', 'relationship_count', 'diagnostic_count',
                  *(f'{lens}_{kind}' for lens in LENSES for kind in ('nodes', 'edges'))], _file_metrics(group))
        csv_entry('graph_metrics.csv', ['lens', 'nodes', 'edges'],
                  ([lens, values['nodes'], values['edges']] for lens, values in sorted(audit['metrics']['graphs'].items())))
        # Manifest does not hash itself. Each listed entry is hashed over its exact uncompressed bytes.
        with archive.open('manifest.json', 'w', force_zip64=True) as writer:
            for chunk in _json_chunks(provenance):
                writer.write(chunk)
    return provenance


def _with_header(columns, rows):
    yield columns
    yield from rows
