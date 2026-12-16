"""Standalone Code Analyzer: explicit, read-only ATLAS provider endpoints.

Retains the Python catalog untouched. The integrated ATLAS parser is opt-in and
returns structural hypotheses, *not* executable hardware/test semantics.
"""
from __future__ import annotations

from pathlib import Path
from code_analyzer.source_analysis import atlas_syntax_response

from code_analyzer.language_providers.inventory import atlas_files, ATLAS_SUFFIXES

def register_atlas_routes(app, analyzer, *, extra_excludes=(), use_gitignore=True) -> None:
    """Register read-only ATLAS endpoints on the existing standalone app."""
    from flask import jsonify, request

    @app.get("/api/atlas/standard-profiles")
    def atlas_standard_profiles():
        from code_analyzer.language_providers._atlas_engine.standard_profiles import standard_catalog
        return jsonify(standard_catalog())

    @app.get("/api/atlas/files")
    def atlas_source_inventory():
        try:
            offset = int(request.args.get("offset", "0"))
            limit = int(request.args.get("limit", "100"))
            query = request.args.get("q", "")
            if offset < 0 or limit < 1:
                raise ValueError("Invalid ATLAS file inventory parameters")
            files = atlas_files(analyzer.project_root, query=query, extra_excludes=extra_excludes, use_gitignore=use_gitignore)
            return jsonify({
                "schema": "code-analyzer.atlas-files@1",
                "repository": analyzer.project_root.name,
                "paths": files[offset:offset + limit],
                "offset": offset,
                "limit": limit,
                "total": len(files),
                "has_more": offset + limit < len(files),
            })
        except (TypeError, ValueError, OSError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/atlas/verify-source")
    def atlas_verify_source():
        from code_analyzer.language_providers.navigation import SourceChangedError, verify_source_revision
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "JSON object required"}), 400
        relative, digest = data.get("path"), data.get("source_sha256")
        if not isinstance(relative, str) or Path(relative).suffix.lower() not in ATLAS_SUFFIXES:
            return jsonify({"error": "Expected repository-relative ATLAS file"}), 400
        try:
            verify_source_revision(relative, analyzer.project_root, digest)
            return jsonify({"relative_path": Path(relative).as_posix(), "source_sha256": digest})
        except (SourceChangedError, FileNotFoundError) as exc:
            return jsonify({"error": "Source changed or disappeared; analyze again"}), 409
        except (OSError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/atlas/analyze")
    def atlas_analyze_selected_file():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "JSON object required"}), 400
        relative = data.get("path")
        if (not isinstance(relative, str) or not relative
                or Path(relative).suffix.lower() not in ATLAS_SUFFIXES):
            return jsonify({"error": "Select a repository-relative ATLAS .as, .atl or .atlas file"}), 400
        try:
            from code_analyzer.language_providers.navigation import SourceChangedError
        except ImportError:
            return jsonify({"error": "ATLAS parser provider is not installed. Apply Code Analyzer UCA-07, UCA-08 and UCA-09 patches."}), 503
        try:
            # The UCA-09 adapter checks path identity, rejects symlinks,
            # fingerprints bytes before and after ATLAS parser execution,
            # and preserves explicit structural-only confidence.
            from code_analyzer.language_providers._atlas_engine.dialect import analysis_config_from_dialect
            if "dialect" in data and not isinstance(data["dialect"], dict):
                raise ValueError("dialect must be an object")
            config = analysis_config_from_dialect(data.get("dialect"))
            return jsonify(atlas_syntax_response(relative, analyzer.project_root, config))
        except SourceChangedError as exc:
            return jsonify({"error": str(exc)}), 409
        except (ValueError, OSError) as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception:
            app.logger.exception("ATLAS provider analysis failed")
            return jsonify({"error": "ATLAS provider analysis failed; check local server logs"}), 500
