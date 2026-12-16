"""Additive, revision-scoped provider evidence in the existing source index.

Only server-produced group artifacts are recorded. The original parser and
Python catalog remain authoritative; this is a rebuildable local lookup cache.
"""
import json

from .group_analysis import SCHEMA, LENSES, _digest, _local_identity
from .language_providers.inventory import resolve_source_scope
from .language_providers.navigation import verify_source_revision
from .source_index import SourceIndexError, _like, _page
from .relationship_evidence import SCHEMA as RELATIONSHIP_SCHEMA, build_relationship_evidence

from .analysis_snapshot import validate_analysis_snapshot, snapshot_parts, content_digest

INDEX_SCHEMA = 'code-analyzer.provider-index@1'
DDL = '''
CREATE TABLE IF NOT EXISTS provider_revisions (
 revision TEXT PRIMARY KEY, schema TEXT NOT NULL, repository_id TEXT NOT NULL,
 manifest_json TEXT NOT NULL, scan_options_json TEXT NOT NULL, configuration_json TEXT NOT NULL, complete INTEGER NOT NULL,
 membership_current INTEGER NOT NULL, counts_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS provider_snapshots (
 revision TEXT PRIMARY KEY REFERENCES provider_revisions(revision) ON DELETE CASCADE,
 snapshot_id TEXT NOT NULL, manifest_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS provider_snapshot_parts (
 revision TEXT NOT NULL REFERENCES provider_snapshots(revision) ON DELETE CASCADE,
 kind TEXT NOT NULL, part_key TEXT NOT NULL, content_json TEXT NOT NULL,
 PRIMARY KEY(revision,kind,part_key));
CREATE TABLE IF NOT EXISTS provider_files (
 revision TEXT NOT NULL REFERENCES provider_revisions(revision) ON DELETE CASCADE,
 source_id TEXT NOT NULL, path TEXT NOT NULL, language TEXT NOT NULL, provider_id TEXT NOT NULL,
 source_sha256 TEXT, status TEXT NOT NULL, error TEXT, configuration_json TEXT NOT NULL,
 diagnostics_json TEXT NOT NULL, PRIMARY KEY(revision, source_id), UNIQUE(revision, path));
CREATE TABLE IF NOT EXISTS provider_nodes (
 revision TEXT NOT NULL, lens TEXT NOT NULL, id TEXT NOT NULL, source_id TEXT NOT NULL,
 local_id TEXT, kind TEXT NOT NULL, name TEXT NOT NULL, line_start INTEGER, line_end INTEGER,
 evidence_json TEXT NOT NULL, PRIMARY KEY(revision, lens, id),
 FOREIGN KEY(revision, source_id) REFERENCES provider_files(revision, source_id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS provider_edges (
 revision TEXT NOT NULL, lens TEXT NOT NULL, id TEXT NOT NULL, source_id TEXT NOT NULL,
 local_id TEXT, kind TEXT NOT NULL, source_node TEXT NOT NULL, target_node TEXT NOT NULL,
 evidence_json TEXT NOT NULL, PRIMARY KEY(revision, lens, id),
 FOREIGN KEY(revision, source_id) REFERENCES provider_files(revision, source_id) ON DELETE CASCADE,
 FOREIGN KEY(revision, lens, source_node) REFERENCES provider_nodes(revision, lens, id) ON DELETE CASCADE,
 FOREIGN KEY(revision, lens, target_node) REFERENCES provider_nodes(revision, lens, id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS provider_relationships (
 revision TEXT NOT NULL, id TEXT NOT NULL, source_id TEXT NOT NULL, lens TEXT NOT NULL,
 source_node TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, evidence_json TEXT NOT NULL,
 PRIMARY KEY(revision,id),
 FOREIGN KEY(revision,source_id) REFERENCES provider_files(revision,source_id) ON DELETE CASCADE,
 FOREIGN KEY(revision,lens,source_node) REFERENCES provider_nodes(revision,lens,id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS provider_relationship_targets (
 revision TEXT NOT NULL, relationship_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
 source_id TEXT NOT NULL, lens TEXT NOT NULL, node_id TEXT NOT NULL,
 PRIMARY KEY(revision,relationship_id,ordinal),
 FOREIGN KEY(revision,relationship_id) REFERENCES provider_relationships(revision,id) ON DELETE CASCADE,
 FOREIGN KEY(revision,source_id) REFERENCES provider_files(revision,source_id) ON DELETE CASCADE,
 FOREIGN KEY(revision,lens,node_id) REFERENCES provider_nodes(revision,lens,id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS provider_relationship_facets (
 revision TEXT NOT NULL, relationship_id TEXT NOT NULL, facet TEXT NOT NULL,
 PRIMARY KEY(revision,relationship_id,facet),
 FOREIGN KEY(revision,relationship_id) REFERENCES provider_relationships(revision,id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS provider_relationship_target_node ON provider_relationship_targets(revision,node_id,relationship_id);
CREATE INDEX IF NOT EXISTS provider_relationship_target_file ON provider_relationship_targets(revision,source_id,relationship_id);
CREATE INDEX IF NOT EXISTS provider_relationship_source_node ON provider_relationships(revision,source_node,kind);
CREATE INDEX IF NOT EXISTS provider_relationship_facet ON provider_relationship_facets(revision,facet,relationship_id);
CREATE INDEX IF NOT EXISTS provider_relationships_kind ON provider_relationships(revision,kind,status);
CREATE INDEX IF NOT EXISTS provider_relationships_source ON provider_relationships(revision,source_id);
CREATE INDEX IF NOT EXISTS provider_nodes_kind ON provider_nodes(revision, lens, kind, name);
CREATE INDEX IF NOT EXISTS provider_nodes_source ON provider_nodes(revision, source_id, line_start, line_end);
CREATE INDEX IF NOT EXISTS provider_edges_from ON provider_edges(revision, lens, source_node, kind);
CREATE INDEX IF NOT EXISTS provider_edges_to ON provider_edges(revision, lens, target_node, kind);
'''


def _json(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False)


def _options(index):
    return [sorted(index.extra_excludes), index.use_gitignore]


def _revision(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
        raise ValueError('Expected a group analysis revision SHA-256')
    return value


def _has_tables(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_revisions'").fetchone() is not None


def _has_snapshots(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_snapshots'").fetchone() is not None


def _get_revision(index, conn, revision):
    if not _has_tables(conn):
        raise SourceIndexError('Provider index has not been built')
    row = conn.execute('SELECT * FROM provider_revisions WHERE revision=?', (revision,)).fetchone()
    if row is None:
        raise SourceIndexError('Group analysis revision is not indexed')
    if row['schema'] != INDEX_SCHEMA or row['repository_id'] != _digest(str(index.root)):
        raise SourceIndexError('Provider index schema or repository identity mismatch')
    return row


def _records(row):
    artifact = row.get('analysis', {}).get('snapshot', {}).get('provider_artifact', {})
    tree = artifact.get('structural_ast', {})
    graph = artifact.get('graph', {})
    syntax = {n['id']: n for n in tree.get('nodes', [])}
    candidates = {n['id']: n for n in graph.get('nodes', [])}
    details = {entry[key]: entry for collection, key in [('symbols', 'symbol_id'), ('references', 'reference_id')]
               for entry in artifact.get(collection, [])}
    edges = {e['id']: e for e in graph.get('edges', [])}
    scopes = {scope['id']: scope for scope in artifact.get('scopes', [])}
    if artifact.get('configuration', {}).get('standard_profile', {}).get('profile_revision', 0) >= 9:
        standard = artifact['standard_symbol_evidence']
        details.update({s['id']: s for s in standard['symbols']})
        scopes.update({s['id']: s for s in standard['scopes']})
    flow = artifact.get('control_flow', {})
    flow_nodes = {n['id']: n for n in flow.get('nodes', [])}
    flow_edges = {e['id']: e for e in flow.get('edges', [])}
    flow_regions = {r['id']: r for r in flow.get('regions', [])}
    config = artifact.get('configuration', tree.get('configuration', {}))
    if flow:
        config = {**config, 'control_flow': {key: flow[key] for key in ('schema', 'analysis_revision', 'analysis_kind', 'coverage', 'limitations', 'configuration')}}
    return syntax, candidates, details, edges, config, artifact.get('diagnostics', []), scopes, flow_nodes, flow_edges, flow_regions


def _graph_node_rows(revision, lens, view, evidence, by_source, cross_outcomes):
    for node in view['nodes']:
        e = evidence[node['id']]
        sid, local = e['source_id'], e['local_id']
        syntax, candidates, details, _, _, _, scopes, flow_nodes, _, flow_regions = by_source[sid]
        record = (candidates if lens == 'graph_view' else flow_nodes if lens == 'control_flow_view' else syntax).get(local)
        if e['kind'] != 'file' and record is None:
            raise SourceIndexError('Graph node lacks provider evidence')
        span = (record or {}).get('navigation_span', (record or {}).get('span')) or {}
        detail = details.get(local) if lens == 'graph_view' else None
        scope_evidence = {} if not detail or 'scope_id' not in detail else {
            'scope_record': scopes.get(detail['scope_id']),
            'body_scope_record': scopes.get(detail.get('body_scope_id'))}
        if lens == 'control_flow_view' and record is not None:
            scope_evidence = {'control_region': flow_regions.get(record['region_id']),
                              'syntax_anchor': syntax.get(record.get('syntax_id'))}
        outcome = cross_outcomes.get((sid, local)) if lens == 'graph_view' else None
        yield (revision, lens, node['id'], sid, local, node['kind'], (record or {}).get('name') or node['label'],
               span.get('start', {}).get('line'), span.get('end', {}).get('line'),
               _json({'mapping': e, 'provider_record': record, 'candidate_detail': detail, **scope_evidence,
                      **({'cross_file_resolution': outcome} if outcome is not None else {})}))

def _graph_edge_rows(revision, lens, view, evidence, by_source):
    for edge in view['edges']:
        e = evidence[edge['id']]
        sid, local = e['source_id'], e['local_id']
        raw = by_source[sid][3].get(local) if lens == 'graph_view' and e['kind'] == 'edge' else None
        if lens == 'control_flow_view' and e['kind'] == 'edge':
            raw = by_source[sid][8].get(local)
            if (raw is None or edge['kind'] != 'control_' + raw['kind']
                    or edge['source'] != _local_identity(sid, 'control-flow', 'node', raw['source'])
                    or edge['target'] != _local_identity(sid, 'control-flow', 'node', raw['target'])):
                raise SourceIndexError('Invalid control flow edge evidence')
        if e['kind'] == 'cross_file_edge':
            raw = e['cross_file_record']
            ref, target = raw['reference'], raw['target']
            if (lens != 'graph_view' or edge['kind'] != 'candidate_cross_file_reference'
                    or sid != ref['source_id'] or sid == target['source_id']
                    or edge['source'] != _local_identity(sid, 'candidate', 'node', ref['local_id'])
                    or edge['target'] != _local_identity(target['source_id'], 'candidate', 'node', target['local_id'])
                    or edge.get('traceable') is not False):
                raise SourceIndexError('Invalid cross-file evidence endpoints')
        yield (revision, lens, edge['id'], sid, local, edge['kind'], edge['source'], edge['target'],
               _json({'mapping': e, 'provider_record': raw, 'label': edge.get('label'),
                      'traceable': edge.get('traceable', False)}))

def record_group(index, group):
    if group.get('schema') != SCHEMA or group.get('repository_id') != _digest(str(index.root)):
        raise SourceIndexError('Group belongs to a different repository or schema')
    revision = _revision(group['analysis_revision'])
    manifest = group['manifest']
    if group.get('scan_options') != _options(index):
        raise SourceIndexError('Group scan options do not match the index')
    files = group['files']
    if [{k: row[k] for k in ('path', 'language', 'provider_id')} for row in files] != manifest['files']:
        raise SourceIndexError('Group source inventory does not match its manifest')
    expected_lenses = set(LENSES) - {'control_flow_view'}
    if manifest['scope']['language'] != 'atlas':
        expected_lenses.remove('graph_view')
    if any(row['status'] == 'analyzed' and 'control_flow_view' in row['analysis'] for row in files):
        expected_lenses.add('control_flow_view')
    if set(group['graphs']) != expected_lenses:
        raise SourceIndexError('Incomplete group graph inventory')
    cross = group.get('cross_file_candidates')
    relationships = group.get('relationship_evidence')
    if relationships != build_relationship_evidence(files, revision=revision, complete=group['complete'], cross_candidates=cross):
        raise SourceIndexError('Relationship evidence differs from retained provider artifacts')
    cross_outcomes = {} if cross is None else {
        (r['reference']['source_id'], r['reference']['local_id']): r for r in cross['references']}
    by_source = {}
    file_rows = []
    for row in files:
        sid = row['source_id']
        if sid in by_source or sid != _digest([group['repository_id'], row['provider_id'], row['path']]):
            raise SourceIndexError('Invalid or duplicate source identity')
        if row['status'] not in ('analyzed', 'failed', 'stale'):
            raise SourceIndexError('Invalid file analysis status')
        if row['status'] == 'analyzed':
            snapshot = row['analysis']['snapshot']
            if (snapshot['relative_path'], snapshot['language'], snapshot['provider_id'], snapshot['source_sha256']) != (
                    row['path'], row['language'], row['provider_id'], row['source_sha256']):
                raise SourceIndexError('Source evidence identity mismatch')
        records = _records(row)
        by_source[sid] = records
        file_rows.append((revision, sid, row['path'], row['language'], row['provider_id'], row.get('source_sha256'),
                          row['status'], row.get('error'), _json(records[4]), _json(records[5])))
    with index._write() as conn:
        for statement in DDL.split(';'):
            if statement.strip():
                conn.execute(statement)
        old = conn.execute('SELECT schema,repository_id FROM provider_revisions WHERE revision=?', (revision,)).fetchone()
        if old and tuple(old) != (INDEX_SCHEMA, group['repository_id']):
            raise SourceIndexError('Existing revision has incompatible identity')
        previous = conn.execute('SELECT snapshot_id FROM provider_snapshots WHERE revision=?', (revision,)).fetchone()
        if previous and previous[0] != group.get('analysis_snapshot', {}).get('snapshot_id'):
            raise SourceIndexError('Snapshot content differs for an existing revision')
        conn.execute('DELETE FROM provider_revisions WHERE revision=?', (revision,))
        conn.execute('INSERT INTO provider_revisions VALUES (?,?,?,?,?,?,?,?,?)',
                     (revision, INDEX_SCHEMA, group['repository_id'], _json(manifest), _json(_options(index)),
                      _json({'dialect': group.get('dialect'), 'relationship_traversal_index': 1, 'relationship_evidence': {k: v for k, v in relationships.items() if k != 'records'}, **({
                          'cross_file_policy': cross['policy'], 'cross_file_summary': cross['summary'],
                          'cross_file_coverage': cross['coverage']} if cross is not None else {})}), int(group['complete']), int(group['membership_current']), _json(group['counts'])))
        conn.executemany('INSERT INTO provider_files VALUES (?,?,?,?,?,?,?,?,?,?)', file_rows)
        node_count = edge_count = 0
        for lens, entry in group['graphs'].items():
            if lens not in LENSES:
                raise SourceIndexError('Unknown group graph lens')
            view = entry['graph_view']
            if view['source_revision'] != revision:
                raise SourceIndexError('Graph revision differs from group revision')
            evidence = {record['id']: record for record in entry['evidence']}
            if len(evidence) != len(entry['evidence']) or len(evidence) != len(view['nodes']) + len(view['edges']):
                raise SourceIndexError('Graph evidence inventory differs from graph')
            conn.executemany('INSERT INTO provider_nodes VALUES (?,?,?,?,?,?,?,?,?,?)',
                             _graph_node_rows(revision, lens, view, evidence, by_source, cross_outcomes))
            conn.executemany('INSERT INTO provider_edges VALUES (?,?,?,?,?,?,?,?,?)',
                             _graph_edge_rows(revision, lens, view, evidence, by_source))
            node_count += len(view['nodes']); edge_count += len(view['edges'])
        def relationship_rows():
            for record in relationships['records']:
                source = record['source']
                for endpoint in [source, *record['targets']]:
                    match = conn.execute('SELECT source_id,local_id FROM provider_nodes WHERE revision=? AND lens=? AND id=?',
                                         (revision, endpoint['lens'], endpoint['graph_node_id'])).fetchone()
                    if match is None or tuple(match) != (endpoint['source_id'], endpoint['local_id']):
                        raise SourceIndexError('Relationship endpoint lacks graph evidence')
                yield (revision, record['id'], source['source_id'], source['lens'], source['graph_node_id'],
                       record['kind'], record['status'], _json(record))
        conn.executemany('INSERT INTO provider_relationships VALUES (?,?,?,?,?,?,?,?)', relationship_rows())
        conn.executemany('INSERT INTO provider_relationship_targets VALUES (?,?,?,?,?,?)',
                         ((revision, r['id'], i, ep['source_id'], ep['lens'], ep['graph_node_id'])
                          for r in relationships['records'] for i, ep in enumerate(r['targets'])))
        conn.executemany('INSERT INTO provider_relationship_facets VALUES (?,?,?)',
                         ((revision, r['id'], facet) for r in relationships['records'] for facet in set(r['facets'])))
        # Validate after the existing record checks, but within the same
        # transaction: no partially updated index can survive a failed seal.
        try:
            snapshot = validate_analysis_snapshot(group)
        except (ValueError, KeyError, TypeError) as exc:
            raise SourceIndexError(f'Snapshot validation failed: {exc}') from exc
        conn.execute('INSERT INTO provider_snapshots VALUES (?,?,?)',
                     (revision, snapshot['snapshot_id'], _json(snapshot)))
        conn.executemany('INSERT INTO provider_snapshot_parts VALUES (?,?,?,?)',
                         ((revision, kind, key, _json(value)) for kind, key, value in snapshot_parts(group)))
    return {'schema': INDEX_SCHEMA, 'state': 'indexed', 'revision': revision,
            'relationships': relationships['summary']['record_count'], 'snapshot_id': snapshot['snapshot_id'],
            'files': len(files), 'nodes': node_count, 'edges': edge_count, 'complete': group['complete']}


def _status(index, conn, row):
    result = {'revision': row['revision'], 'state': 'current', 'atomic_snapshot': False,
              'counts': json.loads(row['counts_json'])}
    if json.loads(row['scan_options_json']) != _options(index):
        return {**result, 'state': 'stale', 'reason': 'scan_options_changed'}
    manifest = json.loads(row['manifest_json'])
    try:
        current = resolve_source_scope(index.root, manifest['scope'], extra_excludes=index.extra_excludes,
                                       use_gitignore=index.use_gitignore)
        if current['selection_id'] != manifest['selection_id'] or not row['membership_current']:
            return {**result, 'state': 'stale', 'reason': 'scope_membership_changed'}
    except (OSError, ValueError):
        return {**result, 'state': 'stale', 'reason': 'scope_unavailable'}
    for file in conn.execute('SELECT path,source_sha256,status FROM provider_files WHERE revision=? ORDER BY path', (row['revision'],)):
        if file['status'] == 'stale':
            return {**result, 'state': 'stale', 'reason': 'source_changed_during_analysis', 'path': file['path']}
        if file['status'] == 'analyzed':
            try:
                verify_source_revision(file['path'], index.root, file['source_sha256'])
            except (OSError, ValueError):
                return {**result, 'state': 'stale', 'reason': 'source_revision_changed', 'path': file['path']}
    if not row['complete']:
        return {**result, 'state': 'partial', 'reason': 'incomplete_analysis'}
    return result


def group_status(index, revision):
    revision = _revision(revision)
    with index._read() as conn:
        return _status(index, conn, _get_revision(index, conn, revision))


def load_group_snapshot(index, revision, *, allow_historical=False, include_group=True):
    """Read and verify retained artifacts in one local index transaction."""
    revision = _revision(revision)
    if type(allow_historical) is not bool or type(include_group) is not bool:
        raise ValueError('Snapshot flags must be boolean')
    with index._read() as conn:
        return _load_snapshot(index, conn, revision, allow_historical=allow_historical,
                              include_group=include_group)


def _load_snapshot(index, conn, revision, *, allow_historical, include_group=True):
    row = _get_revision(index, conn, revision)
    status = _status(index, conn, row)
    if status['state'] != 'current' and not allow_historical:
        raise SourceIndexError(f"Group revision is {status['state']}; explicitly request historical evidence")
    if not _has_snapshots(conn):
        raise SourceIndexError('Revision predates retained snapshots; rerun group analysis')
    stored = conn.execute('SELECT snapshot_id,manifest_json FROM provider_snapshots WHERE revision=?', (revision,)).fetchone()
    if stored is None:
        raise SourceIndexError('Revision predates retained snapshots; rerun group analysis')
    try:
        snapshot = json.loads(stored['manifest_json'])
        if (snapshot['snapshot_id'] != stored['snapshot_id'] or snapshot['analysis_revision'] != revision
                or snapshot['repository_id'] != row['repository_id']):
            raise ValueError('Snapshot identity mismatch')
        expected = {(part['kind'], part['key']): part['sha256'] for part in snapshot['parts']}
        if len(expected) != len(snapshot['parts']):
            raise ValueError('Duplicate snapshot part')
        group, files = {}, {}
        for part in conn.execute('SELECT kind,part_key,content_json FROM provider_snapshot_parts WHERE revision=?', (revision,)):
            kind, key = part['kind'], part['part_key']
            value = json.loads(part['content_json'])
            if expected.pop((kind, key), None) != content_digest(value):
                raise ValueError('Snapshot part digest mismatch')
            if kind == 'section':
                group[key] = value
            elif kind == 'file':
                files[int(key)] = value
            else:
                raise ValueError('Unknown snapshot part')
        if expected or set(files) != set(range(len(files))):
            raise ValueError('Incomplete snapshot parts')
        group['files'] = [files[i] for i in range(len(files))]
        group['analysis_snapshot'] = snapshot
        validate_analysis_snapshot(group)
        if (group['manifest'] != json.loads(row['manifest_json']) or
                group['scan_options'] != json.loads(row['scan_options_json']) or
                group['counts'] != json.loads(row['counts_json']) or
                group['complete'] != bool(row['complete']) or
                group['membership_current'] != bool(row['membership_current'])):
            raise ValueError('Snapshot metadata differs from index')
        indexed_files = {file['source_id']: tuple(file) for file in conn.execute(
            'SELECT source_id,path,language,provider_id,source_sha256,status,error FROM provider_files WHERE revision=?',
            (revision,))}
        keys = ('source_id','path','language','provider_id','source_sha256','status','error')
        if indexed_files != {file['source_id']: tuple(file.get(key) for key in keys) for file in group['files']}:
            raise ValueError('Snapshot source inventory differs from index')
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise SourceIndexError(f'Invalid retained snapshot: {exc}') from exc
    return {'schema': 'code-analyzer.retained-snapshot@1', 'analysis_snapshot': snapshot,
            'status': status, 'integrity_verified': True,
            **({'group': group} if include_group else {})}


def _unpack(row):
    record = dict(row)
    for key in list(record):
        if key.endswith('_json'):
            record[key[:-5]] = json.loads(record.pop(key))
    return record


def group_revisions(index, *, limit=100, offset=0):
    limit, offset = _page(limit, offset)
    if not index.path.exists() and not index.path.is_symlink() and not index.path.parent.is_symlink():
        return {'total': 0, 'items': [], 'limit': limit, 'offset': offset}
    with index._read() as conn:
        if not _has_tables(conn):
            return {'total': 0, 'items': [], 'limit': limit, 'offset': offset}
        args = (_digest(str(index.root)), INDEX_SCHEMA)
        clause = ' FROM provider_revisions WHERE repository_id=? AND schema=?'
        total = conn.execute('SELECT COUNT(*)' + clause, args).fetchone()[0]
        snapshot_column = ('(SELECT snapshot_id FROM provider_snapshots s WHERE s.revision=provider_revisions.revision)'
                           if _has_snapshots(conn) else 'NULL')
        rows = conn.execute('SELECT *, ' + snapshot_column + ' AS snapshot_id' + clause +
                            ' ORDER BY revision LIMIT ? OFFSET ?', (*args, limit, offset))
        return {'total': total, 'limit': limit, 'offset': offset, 'items': [_unpack(row) for row in rows]}


def lookup_group(index, revision, *, collection='nodes', lens=None, language=None, provider_id=None,
                 path=None, kind=None, text=None, line=None, source_id=None, target_id=None,
                 record_id=None, local_id=None, file_id=None,
                 limit=100, offset=0, allow_historical=False):
    revision = _revision(revision)
    limit, offset = _page(limit, offset)
    if collection not in ('files', 'nodes', 'edges') or type(allow_historical) is not bool:
        raise ValueError('Invalid provider index query')
    if lens is not None and lens not in LENSES:
        raise ValueError('Unknown graph lens')
    if collection == 'files' and any(v is not None for v in (lens, kind, text, line, source_id, target_id, record_id, local_id)):
        raise ValueError('Graph filters require nodes or edges')
    if collection != 'edges' and (source_id is not None or target_id is not None):
        raise ValueError('Endpoint filters require edges')
    if text is not None and collection != 'nodes':
        raise ValueError('Name search requires nodes')
    if line is not None and (collection != 'nodes' or not path or type(line) is not int or line < 1):
        raise ValueError('Positive line filter requires node collection and path')
    clauses, args = ['f.revision=?'], [revision]
    for col, value in [('f.language', language), ('f.provider_id', provider_id), ('f.path', path),
                       ('f.source_id', file_id), ('g.id', record_id), ('g.local_id', local_id),
                       ('g.lens', lens), ('g.kind', kind), ('g.source_node', source_id), ('g.target_node', target_id)]:
        if value is not None:
            if not isinstance(value, str):
                raise ValueError('Provider index filters must be strings')
            clauses.append(col + '=?'); args.append(value)
    if text is not None:
        if not isinstance(text, str):
            raise ValueError('Name filter must be a string')
        clauses.append("g.name LIKE ? ESCAPE '\\'"); args.append(_like(text))
    if line is not None:
        clauses.append('g.line_start<=? AND g.line_end>=?'); args.extend([line, line])
    where = ' WHERE ' + ' AND '.join(clauses)
    if collection == 'files':
        base, columns, order = ' FROM provider_files f', 'f.*', 'f.path'
    else:
        base = f' FROM provider_{collection} g JOIN provider_files f ON f.revision=g.revision AND f.source_id=g.source_id'
        columns = 'g.*,f.path,f.language,f.provider_id,f.source_sha256'
        order = 'f.path,g.lens,g.id'
    with index._read() as conn:
        status = _status(index, conn, _get_revision(index, conn, revision))
        if status['state'] != 'current' and not allow_historical:
            raise SourceIndexError(f"Group index is {status['state']}: {status.get('reason')}; reanalyze or explicitly request historical evidence")
        total = conn.execute('SELECT COUNT(*)' + base + where, args).fetchone()[0]
        rows = conn.execute('SELECT ' + columns + base + where + ' ORDER BY ' + order + ' LIMIT ? OFFSET ?',
                            [*args, limit, offset])
        return {'schema': INDEX_SCHEMA, 'status': status, 'total': total, 'limit': limit,
                'offset': offset, 'items': [_unpack(row) for row in rows]}


def _relationship_context(index, conn, revision, allow_historical, *, require_traversal=False):
    if type(allow_historical) is not bool:
        raise ValueError('allow_historical must be boolean')
    row = _get_revision(index, conn, revision)
    configuration = json.loads(row['configuration_json'])
    metadata = configuration.get('relationship_evidence')
    if not metadata or metadata.get('schema') != RELATIONSHIP_SCHEMA:
        raise SourceIndexError('Revision predates relationship indexing; reanalyze source scope')
    if require_traversal and configuration.get('relationship_traversal_index') != 1:
        raise SourceIndexError('Revision predates relationship traversal indexing; reanalyze source scope')
    freshness = _status(index, conn, row)
    if freshness['state'] != 'current' and not allow_historical:
        raise SourceIndexError(f"Group index is {freshness['state']}; reanalyze or explicitly request historical evidence")
    return metadata, freshness


def _relationship_query(revision, *, kind=None, status=None, path=None, record_id=None,
                        source_node=None, target_node=None, target_path=None, facet=None,
                        language=None, basis=None):
    clauses, args = ['r.revision=?'], [revision]
    for column, value in [('r.kind', kind), ('r.status', status), ('f.path', path), ('r.id', record_id),
                          ('r.source_node', source_node), ('f.language', language),
                          ("json_extract(r.evidence_json, '$.basis')", basis)]:
        if value is not None:
            if not isinstance(value, str):
                raise ValueError('Relationship filters must be strings')
            clauses.append(column + '=?'); args.append(value)
    target_filters = []
    for column, value in [('t.node_id', target_node), ('tf.path', target_path)]:
        if value is not None:
            if not isinstance(value, str):
                raise ValueError('Relationship filters must be strings')
            target_filters.append(column + '=?'); args.append(value)
    if target_filters:
        clauses.append('EXISTS (SELECT 1 FROM provider_relationship_targets t JOIN provider_files tf '
                       'ON tf.revision=t.revision AND tf.source_id=t.source_id '
                       'WHERE t.revision=r.revision AND t.relationship_id=r.id AND ' + ' AND '.join(target_filters) + ')')
    if facet is not None:
        if not isinstance(facet, str):
            raise ValueError('Relationship filters must be strings')
        clauses.append('EXISTS (SELECT 1 FROM provider_relationship_facets x WHERE x.revision=r.revision '
                       'AND x.relationship_id=r.id AND x.facet=?)'); args.append(facet)
    return (' FROM provider_relationships r JOIN provider_files f ON f.revision=r.revision '
            'AND f.source_id=r.source_id WHERE ' + ' AND '.join(clauses)), args


def lookup_relationships(index, revision, *, kind=None, status=None, path=None, record_id=None,
                         source_node=None, target_node=None, target_path=None, facet=None,
                         language=None, basis=None, limit=100, offset=0, allow_historical=False):
    revision = _revision(revision)
    limit, offset = _page(limit, offset)
    base, args = _relationship_query(revision, kind=kind, status=status, path=path, record_id=record_id,
                                     source_node=source_node, target_node=target_node, target_path=target_path,
                                     facet=facet, language=language, basis=basis)
    with index._read() as conn:
        metadata, freshness = _relationship_context(index, conn, revision, allow_historical,
            require_traversal=any(v is not None for v in (target_node, target_path, facet)))
        total = conn.execute('SELECT COUNT(*)' + base, args).fetchone()[0]
        rows = conn.execute('SELECT r.evidence_json' + base + ' ORDER BY f.path,r.id LIMIT ? OFFSET ?',
                            [*args, limit, offset])
        return {**metadata, 'status': freshness, 'total': total, 'limit': limit, 'offset': offset,
                'items': [json.loads(r[0]) for r in rows]}


def traverse_relationships(index, revision, *, level='file', operation='neighborhood', seed=None,
                           target=None, direction='outgoing', depth=None, kind=None, status=None,
                           facet=None, language=None, basis=None, limit=100, offset=0, allow_historical=False):
    from .relationship_traversal import traverse
    revision = _revision(revision)
    limit, offset = _page(limit, offset)
    if level not in ('node', 'file'):
        raise ValueError('Invalid traversal level')
    base, args = _relationship_query(revision, kind=kind, status=status, facet=facet, language=language, basis=basis)
    with index._read() as conn:
        metadata, freshness = _relationship_context(index, conn, revision, allow_historical, require_traversal=True)
        for endpoint in (seed, target):
            if endpoint is None:
                continue
            if not isinstance(endpoint, str) or not endpoint:
                raise ValueError('Expected a nonempty endpoint identity')
            sql = ('SELECT 1 FROM provider_files WHERE revision=? AND path=?' if level == 'file' else
                   'SELECT 1 FROM provider_nodes WHERE revision=? AND id=?')
            if conn.execute(sql, (revision, endpoint)).fetchone() is None:
                raise ValueError('Endpoint is not present in the indexed revision')
        rows = conn.execute('SELECT r.evidence_json' + base + ' ORDER BY r.id', args)
        result = traverse((json.loads(r[0]) for r in rows), level=level, operation=operation,
                          seed=seed, target=target, direction=direction, depth=depth, limit=limit, offset=offset)
        return {**result, 'analysis_revision': revision, 'status': freshness,
                'scope_coverage': metadata['scope_coverage'],
                'filters': {'kind': kind, 'status': status, 'facet': facet, 'language': language, 'basis': basis}}


def audit_group_snapshot(index, revision, *, snapshot_id, allow_historical=False,
                         selection=None, diagnostic_limit=100, diagnostic_offset=0):
    """Read-only, exact comparison of retained evidence and its materialized index.

    All comparisons share a SQLite read transaction. Live-source freshness is
    checked sequentially by the snapshot loader, not a filesystem lock.
    """
    revision = _revision(revision)
    _revision(snapshot_id)
    if type(allow_historical) is not bool:
        raise ValueError('Historical flag must be boolean')
    diagnostic_limit, diagnostic_offset = _page(diagnostic_limit, diagnostic_offset)
    if selection is not None and (not isinstance(selection, dict) or
            set(selection) != {'lens', 'kind', 'id'} or
            not all(isinstance(v, str) for v in selection.values()) or
            selection['kind'] not in ('node', 'edge')):
        raise ValueError('Invalid graph selection')
    with index._read() as conn:
        loaded = _load_snapshot(index, conn, revision, allow_historical=allow_historical)
        return _audit_loaded_snapshot(index, conn, loaded, snapshot_id=snapshot_id,
                                      selection=selection, diagnostic_limit=diagnostic_limit,
                                      diagnostic_offset=diagnostic_offset)


def _audit_loaded_snapshot(index, conn, loaded, *, snapshot_id, selection=None,
                           diagnostic_limit=100, diagnostic_offset=0):
    """Shared audit of an already verified snapshot in the same read transaction."""
    from collections import Counter
    from itertools import chain
    revision = loaded['analysis_snapshot']['analysis_revision']
    group = loaded['group']
    if loaded['analysis_snapshot']['snapshot_id'] != snapshot_id:
        raise SourceIndexError('Requested snapshot identity differs from retained revision')
    files = group['files']
    records = group['relationship_evidence']['records']
    by_source = {row['source_id']: _records(row) for row in files}
    cross = group.get('cross_file_candidates')
    outcomes = {} if cross is None else {
        (r['reference']['source_id'], r['reference']['local_id']): r for r in cross['references']}
    graphs = [(lens, entry['graph_view'], {e['id']: e for e in entry['evidence']})
              for lens, entry in group['graphs'].items()]
    checked = {}

    def compare(table, expected):
        # Compare actual full rows, not just counts or IDs. A table at a
        # time keeps the extra working set bounded by the largest table.
        remaining = Counter(expected)
        total = sum(remaining.values())
        for actual in conn.execute(f'SELECT * FROM {table} WHERE revision=?', (revision,)):
            key = tuple(actual)
            if remaining[key] <= 0:
                raise SourceIndexError(f'Snapshot/index mismatch: {table} contains unexpected or changed evidence')
            remaining[key] -= 1
            if not remaining[key]:
                del remaining[key]
        if remaining:
            raise SourceIndexError(f'Snapshot/index mismatch: {table} is missing evidence')
        checked[table] = total

    compare('provider_files', ((revision, row['source_id'], row['path'], row['language'], row['provider_id'],
            row.get('source_sha256'), row['status'], row.get('error'), _json(by_source[row['source_id']][4]),
            _json(by_source[row['source_id']][5])) for row in files))
    compare('provider_nodes', chain.from_iterable(_graph_node_rows(revision, lens, view, evidence, by_source, outcomes)
            for lens, view, evidence in graphs))
    compare('provider_edges', chain.from_iterable(_graph_edge_rows(revision, lens, view, evidence, by_source)
            for lens, view, evidence in graphs))
    compare('provider_relationships', ((revision, r['id'], r['source']['source_id'], r['source']['lens'],
            r['source']['graph_node_id'], r['kind'], r['status'], _json(r)) for r in records))
    compare('provider_relationship_targets', ((revision, r['id'], i, ep['source_id'], ep['lens'], ep['graph_node_id'])
            for r in records for i, ep in enumerate(r['targets'])))
    compare('provider_relationship_facets', ((revision, r['id'], facet) for r in records for facet in set(r['facets'])))
    # The file-pair overview is derived rather than independently indexed.
    # Reconstruct it to ensure its links match the verified detailed lens.
    from .group_graph_presentation import system_graph_view
    if group['system_graph'] != system_graph_view(files, group['graphs'], revision,
                                                 complete=group['complete'], candidates=cross):
        raise SourceIndexError('Snapshot system graph differs from detailed evidence')
    metadata = _get_revision(index, conn, revision)
    configuration = {'dialect': group.get('dialect'), 'relationship_traversal_index': 1,
                     'relationship_evidence': {k: v for k, v in group['relationship_evidence'].items() if k != 'records'}}
    if cross is not None:
        configuration.update(cross_file_policy=cross['policy'], cross_file_summary=cross['summary'],
                             cross_file_coverage=cross['coverage'])
    if json.loads(metadata['configuration_json']) != configuration:
        raise SourceIndexError('Snapshot/index mismatch: revision configuration')
    metrics = {'files': dict(Counter(row['status'] for row in files)), 'graphs': {},
               'relationships': dict(Counter(r['kind'] for r in records)), 'relationship_count': len(records)}
    for lens, entry in [('system', group['system_graph']), *group['graphs'].items()]:
        view = entry['graph_view']
        metrics['graphs'][lens] = {'nodes': len(view['nodes']), 'edges': len(view['edges']),
                                  'node_kinds': dict(Counter(n['kind'] for n in view['nodes'])),
                                  'edge_kinds': dict(Counter(e['kind'] for e in view['edges']))}
    diagnostics = []
    for row in files:
        for ordinal, detail in enumerate(by_source[row['source_id']][5]):
            diagnostics.append({'source_id': row['source_id'], 'path': row['path'], 'source_sha256': row.get('source_sha256'),
                'file_status': row['status'], 'ordinal': ordinal, 'diagnostic': detail})
    metrics['diagnostics'] = {'total': len(diagnostics), 'severity': dict(Counter(d['diagnostic'].get('severity', 'unknown') for d in diagnostics))}
    selected = None
    if selection is not None:
        lens, kind, ident = selection['lens'], selection['kind'], selection['id']
        entry = group['system_graph'] if lens == 'system' else group['graphs'].get(lens)
        if entry is None:
            raise ValueError('Unknown snapshot graph lens')
        record = next((r for r in entry['graph_view'][kind + 's'] if r['id'] == ident), None)
        mapping = next((r for r in entry['evidence'] if r['id'] == ident), None)
        if record is None or mapping is None:
            raise ValueError('Selection is absent from snapshot graph')
        indexed = None
        if lens != 'system':
            indexed = _unpack(conn.execute(f'SELECT * FROM provider_{kind}s WHERE revision=? AND lens=? AND id=?',
                                           (revision, lens, ident)).fetchone())
        selected = {**selection, 'record': record, 'mapping': mapping, 'indexed_record': indexed,
                    'index_basis': 'derived_file_overview' if lens == 'system' else 'exact_index_record'}
    return {'schema': 'code-analyzer.snapshot-consistency@1', 'analysis_revision': revision,
            'snapshot_id': snapshot_id, 'status': loaded['status'], 'index_consistent': True,
            'checked_rows': checked, 'metrics': metrics, 'selection': selected,
            'diagnostics': {'total': len(diagnostics), 'limit': diagnostic_limit, 'offset': diagnostic_offset,
                            'items': diagnostics[diagnostic_offset:diagnostic_offset + diagnostic_limit]}}
