"""Edition registration, dispatch and fail-closed discovery."""
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
import pytest

from code_analyzer.language_providers._atlas_engine import (
    AnalysisConfig, LexerConfig, ParseConfig, analyze_source, validate_source,
    analysis_config_from_dialect, lex_source,
)
from code_analyzer.language_providers._atlas_engine import standard_profiles as registry
from code_analyzer.atlas_profile_options import render_standard_profile_options

PROFILE = registry.IEEE_716_1989
SOURCE = " 100000 BEGIN, ATLAS PROGRAM 'P' $\n 100001 FINISH $\n 999999 TERMINATE, ATLAS PROGRAM 'P' $\n"


def test_catalog_separates_executable_from_planned_and_is_fresh():
    catalog = registry.standard_catalog()
    assert catalog['schema'] == 'code-analyzer.atlas.standard-profiles@1'
    assert {x['id'] for x in catalog['profiles']} == {PROFILE, 'ieee-716-1995'}
    assert next(x for x in catalog['profiles'] if x['id'] == PROFILE)['profile_revision'] == 11
    assert catalog['profiles'][0]['selectable'] is True
    assert all(not x['selectable'] and x['status'] == 'not_implemented' for x in catalog['planned'])
    assert {x['id'] for x in catalog['planned']} == {'ieee-716-1985', 'ieee-416-1984'}
    catalog['profiles'][0]['limitations'].clear()
    assert registry.standard_catalog()['profiles'][0]['limitations']
    with pytest.raises(TypeError):
        registry.STANDARD_PROFILES['new'] = registry.STANDARD_PROFILES[PROFILE]


@pytest.mark.parametrize('profile', ['ieee-716-1985', 'ieee-416-1984', 'unknown', '../lexer', 'IEEE-716-1989'])
def test_unsupported_profiles_fail_closed(profile):
    with pytest.raises(ValueError):
        analysis_config_from_dialect({'profile': profile})
    with pytest.raises(ValueError):
        LexerConfig(standard_profile=profile, doubled_quote_escape=False)
    with pytest.raises(ValueError):
        AnalysisConfig(standard_profile=profile)
    with pytest.raises(ValueError):
        registry.standard_inventory(profile)


def test_standard_parser_cannot_use_generic_terminators():
    with pytest.raises(ValueError):
        ParseConfig(terminators=(';',)).validate_lexer(registry.STANDARD_PROFILES[PROFILE].lexer_config())


def test_registry_dispatches_all_single_file_hooks(monkeypatch):
    # Spy on the actual registered adapter, without adding a fake supported dialect.
    calls = []
    original = registry.STANDARD_PROFILES[PROFILE]
    class Spy:
        def __getattr__(self, name):
            method = getattr(original.backend, name)
            def invoke(*args, **kwargs):
                calls.append(name)
                return method(*args, **kwargs)
            return invoke
    # Every execution hook resolves through the same registry.
    monkeypatch.setattr(registry, 'STANDARD_PROFILES', MappingProxyType({PROFILE: replace(original, backend=Spy())}))
    config = analysis_config_from_dialect({'profile': PROFILE})
    data = analyze_source(SOURCE, config=config).to_dict()
    validation = validate_source(SOURCE, config=config)
    assert data['standard_transfer_evidence'] == validation['standard_transfer_evidence']
    assert {'scanner', 'inventory', 'details', 'project_syntax', 'graph_evidence'} <= set(calls)
    before = len(calls)
    analyze_source('FINISH$').to_dict()
    assert len(calls) == before


def test_selector_derived_from_registry_and_escapes_metadata(monkeypatch):
    import code_analyzer.atlas_profile_options as ui
    template = (Path(__file__).parents[1] / 'code_analyzer/web/templates/report.html').read_text()
    rendered = render_standard_profile_options(template)
    assert 'value="ieee-716-1989" data-standard-profile="true"' in rendered
    assert 'value="ieee-716-1995" data-standard-profile="true" selected' in rendered
    monkeypatch.setattr(ui, 'standard_catalog', lambda: {'profiles': [
        {'id': 'test"<', 'label': '<tag>', 'selectable': True},
        {'id': 'disabled', 'label': 'Unavailable', 'selectable': False}]})
    result = render_standard_profile_options(template)
    assert 'test&quot;&lt;' in result and '&lt;tag&gt;' in result
    assert 'value="disabled"' not in result and 'value="ieee-716-1989"' not in result
    with pytest.raises(ValueError):
        render_standard_profile_options('no marker')


def test_local_catalog_api_and_analysis_rejects_planned(tmp_path):
    pytest.importorskip('flask')
    from code_analyzer.web.app import create_app
    (tmp_path / 'trial.as').write_text(SOURCE)
    with create_app(tmp_path).test_client() as client:
        assert client.get('/api/atlas/standard-profiles').get_json() == registry.standard_catalog()
        assert client.post('/api/atlas/analyze', json={'path': 'trial.as', 'dialect': {'profile': 'ieee-716-1985'}}).status_code == 400
        response = client.post('/api/atlas/analyze', json={'path': 'trial.as', 'dialect': {'profile': PROFILE}})
        assert response.status_code == 200
        assert 'control_flow_view' in response.get_json()
        page = client.get('/')
        assert page.status_code == 200
        assert b'value="ieee-716-1989" data-standard-profile="true"' in page.data
        assert b'value="ieee-716-1995" data-standard-profile="true" selected' in page.data


def test_independent_adapter_can_register_without_1989_fallback(monkeypatch, tmp_path):
    # A deliberately tiny test-only edition proves dispatch, not any real dialect.
    from code_analyzer.language_providers._atlas_engine.lexer import _Scanner
    from code_analyzer.source_analysis import atlas_syntax_response
    from code_analyzer.group_analysis import analyze_source_group
    from code_analyzer.language_providers.inventory import resolve_source_scope
    class TestBackend:
        def metadata(self, profile):
            return {'id': profile.profile_id, 'reference': profile.reference,
                    'profile_revision': profile.revision, 'status': 'test_only'}
        def scanner(self, source, options):
            return _Scanner(source, options)
        def inventory(self, profile_id):
            return []
        def details(self, parsed, profile_id):
            return {'test_only_evidence': True}, ()
        def project_syntax(self, lexical, evidence):
            return lexical
        def graph_evidence(self, evidence):
            return (), ()
        def flow(self, artifact, source_revision):
            return None
        def group_policy(self):
            return 'disabled'
        def resolve_group(self, files, *, complete):
            raise AssertionError('disabled policy must not invoke group resolution')
    profile = registry.StandardProfile('test-only', 'Test fixture', 1, (';',), 'Test only', TestBackend())
    monkeypatch.setattr(registry, 'STANDARD_PROFILES', MappingProxyType({**registry.STANDARD_PROFILES, profile.profile_id: profile}))
    config = analysis_config_from_dialect({'profile': 'test-only'})
    data = analyze_source('A;B;', config=config).to_dict()
    assert data['test_only_evidence'] and 'standard_outer_grammar' not in data
    assert data['coverage']['terminated_statement_count'] == 2
    assert data['configuration']['standard_profile']['id'] == 'test-only'
    assert validate_source('A;B;', config=config)['test_only_evidence']
    (tmp_path / 'test.as').write_text('A;B;')
    response = atlas_syntax_response('test.as', tmp_path, config)
    assert 'control_flow_view' not in response
    manifest = resolve_source_scope(tmp_path, {'mode': 'repository', 'language': 'atlas'})
    result = analyze_source_group(tmp_path, {'scope': manifest['scope'], 'selection_id': manifest['selection_id'],
                                            'dialect': {'profile': 'test-only'}})
    assert result['complete'] and not result['cross_file_resolution']
    assert result['files'][0]['analysis']['snapshot']['provider_artifact']['test_only_evidence']


def test_catalog_endpoint_handler_without_flask(monkeypatch):
    import runpy
    import sys
    from types import SimpleNamespace
    routes = {}
    def register(path):
        def bind(fn):
            routes[path] = fn
            return fn
        return bind
    monkeypatch.setitem(sys.modules, 'flask', SimpleNamespace(jsonify=lambda value: value, request=None))
    path = Path(__file__).parents[1] / 'code_analyzer/web/atlas_routes.py'
    runpy.run_path(str(path))['register_atlas_routes'](SimpleNamespace(get=register, post=register), None)
    assert routes['/api/atlas/standard-profiles']() == registry.standard_catalog()
