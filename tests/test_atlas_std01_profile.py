"""Initial IEEE profile routing/evidence only; no grammar conformance claim."""
from dataclasses import replace
from pathlib import Path

import pytest

from code_analyzer.language_providers._atlas_engine import (
    analysis_config_from_dialect, analyze_source, validate_source, validate_corpus,
)
from code_analyzer.language_providers.navigation import build_navigation_snapshot
from code_analyzer.atlas_graph_presentation import atlas_graph_view

PROFILE = {'profile': 'ieee-716-1989'}
# Authored test data: partial heads, not certified complete C/ATLAS programs.
SOURCE = " 100000 BEGIN, ATLAS PROGRAM 'DEMO' $\n 999999 TERMINATE, ATLAS PROGRAM 'DEMO' $\n"


def test_standard_profile_source_evidence_roundtrip():
    config = analysis_config_from_dialect(PROFILE)
    result = analyze_source(SOURCE, config=config)
    data = result.to_dict()
    assert result.parsed.to_source() == SOURCE
    assert data['configuration']['standard_profile']['id'] == PROFILE['profile']
    assert data['configuration']['parser']['terminators'] == ['$']
    assert not data['configuration']['block_rules']
    assert data['coverage']['terminated_statement_count'] == 2
    obs = data['standard_boundary_observations']
    assert [(x['role'], x['section']) for x in obs] == [('program_open', '4.1.1'), ('program_close', '4.1.2')]
    for x in obs:
        assert SOURCE[x['span']['start']['offset']:x['span']['end']['offset']] in ('BEGIN, ATLAS PROGRAM', 'TERMINATE, ATLAS PROGRAM')
        assert x['status'] == 'head_candidate_only'
    assert not data['interpretation']['grammar_validated']
    assert not data['coverage']['grammar_validated']
    assert data['summary']['grammar_validated_count'] == 0
    assert all(x['source_evidence'] for x in data['grammar_register'])
    assert not data['structural_ast']['summary']['complete_block_candidates']


def test_module_heads_and_no_quoted_group_or_unterminated_false_matches():
    text = " 100000 BEGIN, ATLAS MODULE 'D'$\n 100001 TERMINATE, ATLAS MODULE 'D'$\n        APPLY 'BEGIN, ATLAS PROGRAM'$\n        (BEGIN, ATLAS PROGRAM)$\n        BEGIN ATLAS MODULE$\n        BEGIN, ATLAS MODULE"
    data = analyze_source(text, config=analysis_config_from_dialect(PROFILE)).to_dict()
    assert [x['role'] for x in data['standard_boundary_observations']] == ['module_open', 'module_close']


@pytest.mark.parametrize('override', [
    {'terminators': [';']}, {'block_rules': []}, {'symbols': {}}, {'control_flow': {}},
    {'line_comments': ['//']}, {'doubled_quote_escape': False}, {'strict': 'yes'},
])
def test_reject_generic_overrides(override):
    with pytest.raises(ValueError):
        analysis_config_from_dialect({**PROFILE, **override})


def test_no_implicit_fallback_and_config_consistency():
    with pytest.raises(ValueError):
        analysis_config_from_dialect({'profile':'ieee-716-1995'})
    with pytest.raises(ValueError):
        replace(analysis_config_from_dialect(), standard_profile=PROFILE['profile'])
    assert analysis_config_from_dialect({**PROFILE, 'strict':True}).parser.strict
    generic = analyze_source(SOURCE).to_dict()
    assert 'standard_profile' not in generic['configuration']
    assert 'standard_boundary_observations' not in generic


def test_profile_revision_binding_and_validation(tmp_path):
    (tmp_path / 'demo.as').write_text(SOURCE)
    config = analysis_config_from_dialect(PROFILE)
    standard = build_navigation_snapshot('demo.as', tmp_path, include_provider_artifact=True, atlas_config=config)
    generic = build_navigation_snapshot('demo.as', tmp_path, include_provider_artifact=True)
    assert standard['source_sha256'] == generic['source_sha256']
    assert atlas_graph_view(standard)['source_revision'] != atlas_graph_view(generic)['source_revision']
    validation = validate_source(SOURCE, config=config)
    corpus = validate_corpus(tmp_path, config=config)
    assert validation['standard_boundary_observations'] == standard['provider_artifact']['standard_boundary_observations']
    assert corpus['files'][0]['configuration']['standard_profile'] == validation['configuration']['standard_profile']
    assert corpus['summary']['grammar_validated_statement_count'] == 0


def test_selector_contains_only_implemented_standard_target():
    template = (Path(__file__).parents[1] / 'code_analyzer/web/templates/report.html').read_text()
    assert 'value="ieee-716-1989"' in template
    assert 'value="ieee-716-1995"' not in template
