"""STD-10 regression and authored evidence checks; no real-source claim."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

from code_analyzer.language_providers._atlas_engine import (
    analysis_config_from_dialect, analyze_source, validate_source,
)
from code_analyzer.language_providers._atlas_engine.reviewed_validation import (
    MANIFEST_SCHEMA, validate_reviewed_corpus,
)

SOURCE = b"        BEGIN, ATLAS PROGRAM 'EXAMPLE'$\n        FINISH$\n        TERMINATE, ATLAS PROGRAM 'EXAMPLE'$\n"
PROFILE = 'ieee-716-1989'
CONFIG = analysis_config_from_dialect({'profile': PROFILE})


def manifest(root):
    (root / 'sample.as').write_bytes(SOURCE)
    return {'schema': MANIFEST_SCHEMA, 'profile': PROFILE, 'profile_revision': 11,
            'cases': [{'path': 'sample.as', 'sha256': sha256(SOURCE).hexdigest(),
                       'origin': 'authored_fixture', 'reference': 'Hand-authored boundary and FINISH fixture',
                       'checks': [{'path': ['summary', 'statement_count'], 'expected': 3, 'basis': 'Three terminated statements in fixture'},
                                  {'path': ['standard_outer_grammar', 'units', 0, 'status'], 'expected': 'paired_boundaries_body_pending', 'basis': 'Matching named program boundaries'},
                                  {'path': ['standard_transfer_evidence', 'transfers', 0, 'kind'], 'expected': 'finish', 'basis': 'Explicit FINISH statement'}]}]}


def test_ledger_matches_analysis_and_validation():
    a = analyze_source(SOURCE.decode(), config=CONFIG).to_dict()
    v = validate_source(SOURCE.decode(), config=CONFIG)
    ledger = a['standard_coverage_ledger']
    assert ledger == v['standard_coverage_ledger']
    assert not ledger['grammar_conformance_verified']
    assert ledger['summary']['verified_production_rows'] == 0
    assert ledger['summary']['partial_rows'] + ledger['summary']['pending_rows'] == len(ledger['rows'])
    assert len({r['id'] for r in ledger['rows']}) == len(ledger['rows'])
    assert all(r['remaining_requirements'] and not r['production_conformance_verified'] for r in ledger['rows'])
    for row in ledger['rows']:
        for module in row['authored_test_modules']:
            assert Path(__file__).with_name(module + '.py').is_file()
    assert ledger['acceptance_basis']['status'] == 'pending_standard_derived_coverage'
    assert not ledger['acceptance_basis']['real_source_required']
    assert 'standard_coverage_ledger' not in analyze_source(SOURCE.decode()).to_dict()
    assert 'standard_coverage_ledger' not in validate_source(SOURCE.decode())


def test_declared_fixture_expectations(tmp_path):
    m = manifest(tmp_path)
    report = validate_reviewed_corpus(tmp_path, m)
    assert report['all_declared_expectations_matched'], report
    assert report['summary']['matched_authored_fixtures'] == 1
    assert report['summary']['matched_declared_real_sources'] == 0
    assert not report['real_source_required']
    assert not report['grammar_conformance_verified']
    m['cases'][0]['origin'] = 'user_supplied_real_source'
    report = validate_reviewed_corpus(tmp_path, m)
    assert report['summary']['matched_declared_real_sources'] == 1
    assert not report['real_source_required']


def test_mismatch_missing_and_stale(tmp_path):
    m = manifest(tmp_path)
    m['cases'][0]['checks'][0]['expected'] = 4
    m['cases'][0]['checks'][1]['path'] = ['standard_outer_grammar', 'units', 100]
    report = validate_reviewed_corpus(tmp_path, m)
    assert not report['all_declared_expectations_matched']
    assert [c['status'] for c in report['cases'][0]['checks']] == ['mismatch', 'missing_result', 'matched']
    (tmp_path / 'sample.as').write_bytes(SOURCE + b' ')
    report = validate_reviewed_corpus(tmp_path, m)
    assert report['cases'][0]['reason'] == 'source_revision_mismatch'
    assert not report['cases'][0]['checks']
    (tmp_path / 'sample.as').unlink()
    assert validate_reviewed_corpus(tmp_path, m)['summary']['blocked'] == 1


@pytest.mark.parametrize('path', ['../sample.as', '/sample.as', 'x/../sample.as', 'x//sample.as', 'x\\sample.as'])
def test_reject_outside_or_noncanonical_path(tmp_path, path):
    m = manifest(tmp_path)
    m['cases'][0]['path'] = path
    with pytest.raises(ValueError):
        validate_reviewed_corpus(tmp_path, m)


def test_symlink_and_revision_rejection(tmp_path):
    m = manifest(tmp_path)
    (tmp_path / 'link.as').symlink_to(tmp_path / 'sample.as')
    m['cases'][0]['path'] = 'link.as'
    assert validate_reviewed_corpus(tmp_path, m)['summary']['blocked'] == 1
    m['profile_revision'] = 9
    with pytest.raises(ValueError):
        validate_reviewed_corpus(tmp_path, m)


def test_manifest_must_have_independent_declared_checks(tmp_path):
    base = manifest(tmp_path)
    for change in ({'checks': []}, {'reference': ''}, {'origin': 'unknown'}, {'sha256': ''}):
        m = deepcopy(base)
        m['cases'][0].update(change)
        with pytest.raises(ValueError):
            validate_reviewed_corpus(tmp_path, m)
    m = deepcopy(base)
    m['cases'][0]['checks'][0]['path'] = ['summary', -1]
    with pytest.raises(ValueError):
        validate_reviewed_corpus(tmp_path, m)
