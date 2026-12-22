"""Reusable local single-file analysis responses for both source providers."""
from hashlib import sha256
import json
from code_analyzer.language_providers.navigation import (
    SourceChangedError, build_python_syntax_snapshot, verify_source_revision,
)
from code_analyzer.syntax_tree_presentation import syntax_analysis_views


def atlas_syntax_response(relative, root, config):
    from code_analyzer.language_providers.navigation import build_navigation_snapshot
    snapshot = build_navigation_snapshot(
        relative, root, include_provider_artifact=True, atlas_config=config
    )
    if snapshot["language"] != "atlas":
        raise ValueError("Selected source did not resolve to the ATLAS provider")
    from code_analyzer.atlas_graph_presentation import atlas_graph_view
    from code_analyzer.language_providers._atlas_engine.reconnaissance import _decode_source
    # Bind the displayed text to exactly the hashed local bytes, and
    # independently check the parser's decoded source identity.
    raw = verify_source_revision(relative, root,
                                 snapshot["source_sha256"], capture=True)
    text, encoding = _decode_source(raw)
    source = snapshot["provider_artifact"]["source"]
    if (sha256(text.encode("utf-8")).hexdigest() != source["decoded_text_sha256_utf8"]
            or len(text) != source["decoded_length"]):
        raise SourceChangedError("Displayed source does not match the parsed text; analyze again")
    candidate_view = atlas_graph_view(snapshot)
    views = syntax_analysis_views(snapshot["provider_artifact"]["structural_ast"],
        relative_path=snapshot["relative_path"], source_revision=candidate_view["source_revision"])
    response = {"ok": True, "snapshot": snapshot,
                    "graph_view": candidate_view, **views,
                    "source_view": {"relative_path": snapshot["relative_path"],
                                    "source_sha256": snapshot["source_sha256"],
                                    "encoding": encoding, "text": text}}

    if config is not None and config.standard_profile is not None:
        from .language_providers._atlas_engine.standard_profiles import require_standard_profile
        from .control_flow import attach_control_flow
        backend = require_standard_profile(config.standard_profile).backend
        if config.standard_profile == "ieee-716-1995":
            from .program_graph_presentation import program_graph_view
            from .overview_presentation import overview_graph_view
            from .semantic_graph_presentation import semantic_graph_views
            response["semantic_graph_views"] = semantic_graph_views(
                snapshot["provider_artifact"], relative_path=snapshot["relative_path"],
                source_revision=views["ast_graph_view"]["source_revision"])
            response["overview_graph_view"] = overview_graph_view(
                snapshot["provider_artifact"]["standard_program_overview"],
                relative_path=snapshot["relative_path"],
                source_revision=views["ast_graph_view"]["source_revision"])
            response["program_graph_view"] = program_graph_view(
                snapshot["provider_artifact"], relative_path=snapshot["relative_path"],
                source_revision=views["ast_graph_view"]["source_revision"])
        flow = backend.flow(snapshot['provider_artifact'], views['ast_graph_view']['source_revision'])
        if flow is not None:
            response = attach_control_flow(response, flow)
    elif config is not None and config.control_flow is not None:
        from .language_providers.atlas_control_flow import build_atlas_control_flow
        from .control_flow import attach_control_flow
        flow = build_atlas_control_flow(snapshot['provider_artifact'], config.control_flow,
                                        source_revision=views['ast_graph_view']['source_revision'])
        response = attach_control_flow(response, flow)
    return response


def python_syntax_response(relative, root, *, include_control_flow=True):
    snapshot, source = build_python_syntax_snapshot(relative, root)
    tree = snapshot['provider_artifact']['structural_ast']
    identity = [snapshot['provider_id'], snapshot['relative_path'], snapshot['source_sha256'], tree['configuration']]
    revision = sha256(json.dumps(identity, sort_keys=True).encode('utf-8')).hexdigest()
    response = {"ok": True, "snapshot": snapshot,
                **syntax_analysis_views(tree, relative_path=snapshot['relative_path'], source_revision=revision),
                "source_view": source}
    if include_control_flow:
        from .language_providers.python_control_flow import build_python_control_flow
        from .control_flow import attach_control_flow
        flow = build_python_control_flow(tree, source_revision=revision)
        if flow is not None:
            response = attach_control_flow(response, flow)
    return response
