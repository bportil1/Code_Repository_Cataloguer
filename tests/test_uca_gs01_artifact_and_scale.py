"""Complete, local provider artifacts and removal of fixed processing ceilings."""
import hashlib
import json

import pytest

from code_analyzer.language_providers.navigation import (
    build_navigation_snapshot, _verified_source_digest,
)
from code_analyzer.language_providers._atlas_engine.reconnaissance import DEFAULT_MAX_BYTES
from code_analyzer.source_evidence_navigation import inspect_verified_finding


def test_atlas_artifact_preserves_graph_and_original_evidence(tmp_path):
    source = 'TEST ALPHA$\nMEASURE VOLTAGE$\nEND$\n'
    path = tmp_path / 'sample.as'
    path.write_text(source)
    nav = build_navigation_snapshot(path.name, tmp_path)
    full = build_navigation_snapshot(path.name, tmp_path, include_provider_artifact=True)
    assert 'provider_artifact' not in nav
    artifact = full['provider_artifact']
    assert {k: v for k, v in full.items() if k not in {'provider_artifact', 'artifact_policy'}} == nav
    assert artifact['schema'] == 'code-analyzer.atlas.analysis@1'
    assert artifact['summary']['statement_count'] == 3
    assert artifact['summary']['terminated_count'] == 3
    assert artifact['summary']['operation_candidate_count'] == 1
    assert len(artifact['graph']['nodes']) == 4
    assert len(artifact['graph']['edges']) == 3
    assert {n['id'] for n in artifact['graph']['nodes']} == {n['id'] for n in full['items']}
    assert {e['relationship'] for e in artifact['graph']['edges']} == {'adjacent_in_source', 'candidate_operation_annotation'}
    assert all(e['execution_semantics'] == 'unknown' for e in artifact['graph']['edges'])
    assert full['source_sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert full['semantics_verified'] is False
    assert json.loads(json.dumps(full))['provider_artifact'] == artifact
    assert path.read_text() == source


def test_python_full_artifact_uses_same_opt_in_contract(tmp_path):
    (tmp_path / 'example.py').write_text('def work():\n    return 1\n')
    snap = build_navigation_snapshot('example.py', tmp_path, include_provider_artifact=True)
    assert snap['provider_id'] == 'python.ast'
    assert snap['provider_artifact']['functions'][0]['name'] == 'work'
    assert snap['provider_artifact']['path'] == 'example.py'


def test_navigation_does_not_drop_more_than_5000_items(tmp_path):
    (tmp_path / 'large.as').write_text('END$\n' * 5001)
    snap = build_navigation_snapshot('large.as', tmp_path, include_provider_artifact=True)
    assert len(snap['items']) == 5001
    assert len(snap['provider_artifact']['graph']['edges']) == 5000
    assert snap['provider_artifact']['summary']['terminated_count'] == 5001


def test_large_source_digest_and_evidence_are_not_size_limited(tmp_path):
    data = (b'#' + b'a' * 9000000 + b'\n') + b'x = 1\n' * 100
    path = tmp_path / 'large.py'
    path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    assert _verified_source_digest(path, tmp_path) == digest
    result = inspect_verified_finding({
        'producer_module': 'pypique', 'finding_id': 'f', 'project_id': 'p',
        'relative_path': path.name, 'source_sha256': digest,
        'start_line': 1, 'end_line': 101,
    }, repository_root=tmp_path, active_project_id='p')
    assert result['excerpt'] == data.decode().rstrip('\n')
    assert DEFAULT_MAX_BYTES is None
