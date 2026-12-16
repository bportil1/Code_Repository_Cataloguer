"""CPU process execution must preserve the complete serial scientific artifact."""
import pytest

from code_analyzer import group_analysis as group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.analysis_snapshot import validate_analysis_snapshot


def request(root, language='atlas', dialect=None):
    manifest = resolve_source_scope(root, {'mode': 'repository', 'language': language})
    result = {'scope': manifest['scope'], 'selection_id': manifest['selection_id']}
    if dialect is not None:
        result['dialect'] = dialect
    return result


@pytest.mark.parametrize('language,dialect', [('atlas', {'profile': 'ieee-716-1989'}),
                                               ('atlas', {'profile': 'dollar'}), ('python', None)])
def test_parallel_complete_result_parity(tmp_path, monkeypatch, language, dialect):
    if group._available_cpu_count() < 2:
        pytest.skip('Two available CPUs required for actual process test')
    if language == 'atlas':
        (tmp_path / 'a.as').write_text("        BEGIN, ATLAS PROGRAM$\n        DECLARE, EXTERNAL, VARIABLE, 'X' IS INTEGER$\n        FINISH$\n        TERMINATE, ATLAS PROGRAM$\n")
        (tmp_path / 'b.as').write_text("        BEGIN, ATLAS MODULE 'M'$\n        DECLARE, GLOBAL, VARIABLE, 'X' IS INTEGER$\n        TERMINATE, ATLAS MODULE 'M'$\n")
        (tmp_path / 'c.as').write_text('        IF, X, THEN$\n')
    else:
        (tmp_path / 'a.py').write_text('def f():\n    return 1\n')
        (tmp_path / 'b.py').write_text('x = 2\n')
        (tmp_path / 'c.py').write_bytes(b'# coding: unavailable_encoding\n')
    req = request(tmp_path, language, dialect)
    serial = group.analyze_source_group(tmp_path, req)
    # Spawned workers import the real implementation, unlike the parent.
    def forbidden(*args, **kwargs):
        pytest.fail('parallel request unexpectedly parsed in parent')
    monkeypatch.setattr(group, 'atlas_syntax_response', forbidden)
    monkeypatch.setattr(group, 'python_syntax_response', forbidden)
    parallel = group.analyze_source_group(tmp_path, {**req, 'workers': 2})
    assert parallel == serial
    validate_analysis_snapshot(parallel)


@pytest.mark.parametrize('workers', [0, -2, True, 2.5, '2', None])
def test_invalid_worker_count(tmp_path, workers):
    (tmp_path / 'a.as').write_text('END$')
    with pytest.raises(ValueError, match='positive integer'):
        group.analyze_source_group(tmp_path, {**request(tmp_path), 'workers': workers})


def test_single_file_resource_bound(tmp_path, monkeypatch):
    (tmp_path / 'a.as').write_text('END$')
    req = request(tmp_path)
    def forbidden(*args, **kwargs):
        pytest.fail('one file does not need a process pool')
    monkeypatch.setattr(group, 'ProcessPoolExecutor', forbidden)
    assert group.analyze_source_group(tmp_path, {**req, 'workers': 1000}) == group.analyze_source_group(tmp_path, req)


def test_worker_failure_is_not_silently_retried(tmp_path, monkeypatch):
    for path in ['a.as', 'b.as']:
        (tmp_path / path).write_text('END$')
    monkeypatch.setattr(group, '_available_cpu_count', lambda: 2)
    def broken(*args, **kwargs):
        raise group.BrokenProcessPool('test failure')
    monkeypatch.setattr(group, 'ProcessPoolExecutor', broken)
    with pytest.raises(ValueError, match='retry explicitly'):
        group.analyze_source_group(tmp_path, {**request(tmp_path), 'workers': 2})
