"""Revision-bound retained group analysis, not an atomic filesystem snapshot.

Hashes detect inconsistent or changed artifacts; they are not signatures or
proof of semantic correctness. The index's operational status is deliberately
outside the immutable snapshot payload.
"""
from hashlib import sha256
import json

SCHEMA = 'code-analyzer.analysis-snapshot@1'
# Bump this basis if derived group construction changes independently of the
# provider responses. A retained revision must never silently change content.
REVISION_BASIS = 'code-analyzer.group-revision@2'


def content_digest(value):
    digest = sha256()
    encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=True,
                               separators=(',', ':'), allow_nan=False)
    for chunk in encoder.iterencode(value):
        digest.update(chunk.encode('ascii'))
    return digest.hexdigest()


def file_digest(row):
    return content_digest(row)


def group_revision(*, repository_id, manifest, scan_options, dialect, policy,
                   membership_current, files):
    """Bind complete retained per-file responses, including provider versions,
    diagnostics and presentation data, before deriving revision-bound graphs.
    """
    return content_digest([SCHEMA, REVISION_BASIS, repository_id, manifest, scan_options, dialect,
                           policy, membership_current, [file_digest(row) for row in files]])


def snapshot_parts(group):
    """Stable part keys; split file artifacts rather than one giant DB row."""
    for key in sorted(group):
        if key not in ('analysis_snapshot', 'source_index', 'files'):
            yield 'section', key, group[key]
    for ordinal, row in enumerate(group['files']):
        yield 'file', str(ordinal), row


def build_analysis_snapshot(group):
    parts = [{'kind': kind, 'key': key, 'sha256': content_digest(value)}
             for kind, key, value in snapshot_parts(group)]
    body = {'schema': SCHEMA, 'analysis_revision': group['analysis_revision'],
            'repository_id': group['repository_id'],
            'selection_id': group['manifest']['selection_id'],
            'complete': group['complete'], 'atomic_snapshot': False,
            'parts': parts}
    return {**body, 'snapshot_id': content_digest(body)}


def validate_analysis_snapshot(group):
    snapshot = group.get('analysis_snapshot')
    if snapshot != build_analysis_snapshot(group):
        raise ValueError('Snapshot content differs from retained analysis')
    expected = group_revision(repository_id=group['repository_id'], manifest=group['manifest'],
        scan_options=group['scan_options'], dialect=group['dialect'], policy=group['cross_file_policy'],
        membership_current=group['membership_current'], files=group['files'])
    if expected != group['analysis_revision']:
        raise ValueError('Snapshot source revision differs from retained analysis')
    for entry in [*group['graphs'].values(), group['system_graph']]:
        if entry['graph_view']['source_revision'] != expected:
            raise ValueError('Snapshot graph revision differs from retained analysis')
    if group['relationship_evidence']['analysis_revision'] != expected:
        raise ValueError('Snapshot relationship revision differs from retained analysis')
    return snapshot
