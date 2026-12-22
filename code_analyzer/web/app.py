#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Callable

from flask import Flask, Response, abort, jsonify, make_response, request, stream_with_context

from code_analyzer.api import CodeAnalyzer
from code_analyzer.browser_policy import render_catalog_page
from code_analyzer.atlas_profile_options import render_standard_profile_options

ROOT = Path(__file__).resolve().parent


def create_app(
    project_root: Path,
    extra_excludes=None,
    use_gitignore=True,
    *,
    on_analysis: Callable[[CodeAnalyzer, str], Any] | None = None,
):
    analyzer = CodeAnalyzer(
        project_root,
        extra_excludes=extra_excludes or set(),
        use_gitignore=use_gitignore,
    )

    app = Flask(__name__)

    # UCA: expose the existing ATLAS provider in standalone Code Analyzer.
    from .atlas_routes import register_atlas_routes
    register_atlas_routes(app, analyzer, extra_excludes=extra_excludes, use_gitignore=use_gitignore)
    from .python_syntax_routes import register_python_syntax_routes
    register_python_syntax_routes(app, analyzer, extra_excludes=extra_excludes, use_gitignore=use_gitignore)

    from .source_scope_routes import register_source_scope_routes
    register_source_scope_routes(app, analyzer, extra_excludes=extra_excludes, use_gitignore=use_gitignore)

    def notify_analysis(event: str) -> None:
        """Notify an optional host that this analyzer instance changed state.

        The standalone application has no dependency on PAH. Hosts may inject
        a callback when embedding the UI so they can synchronize their own
        artifact/session state from this public ``CodeAnalyzer`` instance.
        Callback failures are logged but never make standalone analyzer actions
        fail.
        """
        if on_analysis is None:
            return
        try:
            on_analysis(analyzer, str(event))
        except Exception:
            app.logger.exception("Analyzer host synchronization callback failed")

    @app.get("/pah-shared/<asset>")
    def shared_table_asset(asset: str):
        """Serve only approved local assets from the installed shared package."""
        if asset not in {"table.css", "table_view.mjs", "table_component.mjs", "table_exports.mjs",
                         "interactive_graph_view.mjs", "interactive_graph_view.css"}:
            abort(404)
        try:
            from pah_shared import static_asset
            content = static_asset(asset).read_bytes()
        except (ImportError, OSError, ValueError, KeyError):
            abort(503, description="Approved PAH_Shared asset is unavailable in the installed package.")
        mime = "text/css" if asset.endswith(".css") else "text/javascript"
        return Response(content, mimetype=mime, headers={"Cache-Control": "no-cache"})

    @app.get("/")
    def index():
        catalog = analyzer.catalog_dict(refresh=False)
        html = render_standard_profile_options((ROOT / "templates" / "report.html").read_text(encoding="utf-8"))
        css = "\n".join(
            (ROOT / "static" / filename).read_text(encoding="utf-8")
            for filename in (
                "catalog.css",
                "refactor.css",
                "similarity.css",
                "pah-module-theme.css",
                "pah-compat.css",
                "atlas.css",
            )
        )
        # Keep each module in its own script element. A repository-specific
        # rendering error in one view must not prevent repository controls or
        # the other tabs from initializing.
        scripts = [
            (ROOT / "static" / filename).read_text(encoding="utf-8")
            for filename in (
                "catalog.js",
                "shared_graph_loader.js",
                "repository_map.js",
                "refactor.js",
                "similarity.js",
                "repository_session.js",
                "cross_file_view.js",
                "atlas_record_search.js",
                "atlas.js",
            )
        ]
        controls = (ROOT / "templates" / "refactor_controls.html").read_text(
            encoding="utf-8"
        )
        rendered, policy = render_catalog_page(
            html, css=css, scripts=scripts, catalog=catalog, controls=controls,
        )
        response = make_response(rendered)
        # Every supported workflow uses local assets or same-origin API calls.
        # This boundary remains local even if the host enables external access.
        response.headers["Content-Security-Policy"] = policy
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-DNS-Prefetch-Control"] = "off"
        # Repository switching changes process-local state. Never let the browser
        # reuse the HTML/embedded catalog from the previous repository.
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    @app.get("/api/catalog")
    def api_catalog():
        return jsonify(analyzer.catalog_dict(refresh=True))

    @app.get("/api/repository/current")
    def repository_current():
        return jsonify(analyzer.status())

    @app.post("/api/repository/open")
    def repository_open():
        payload = request.get_json(silent=True) or {}
        try:
            result = analyzer.open_repository(str(payload.get("path", "")))
            notify_analysis("open")
            return jsonify(result)
        except (OSError, TypeError, ValueError) as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        except Exception as exc:
            app.logger.exception("Repository load failed")
            return jsonify({
                "success": False,
                "error": f"{type(exc).__name__}: {exc}",
            }), 500

    @app.post("/api/repository/reload")
    def repository_reload():
        try:
            result = analyzer.reload()
            notify_analysis("reload")
            return jsonify(result)
        except Exception as exc:
            app.logger.exception("Repository reload failed")
            return jsonify({
                "success": False,
                "error": f"{type(exc).__name__}: {exc}",
            }), 500

    @app.post("/api/repository/network")
    def repository_network():
        payload = request.get_json(silent=True) or {}
        try:
            raw_depth = payload.get("depth", "all")
            depth = None if raw_depth in (None, "all") else int(raw_depth)
            return jsonify(analyzer.call_network(
                str(payload.get("focus_id", "")),
                depth=depth,
                include_incoming=bool(payload.get("include_incoming", True)),
                include_outgoing=bool(payload.get("include_outgoing", True)),
            ))
        except (KeyError, TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/repository/network/view")
    def repository_network_view():
        """Opt-in presentation; the original network endpoint stays unchanged."""
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Expected a JSON object"}), 400
        try:
            raw_depth = payload.get("depth", "all")
            if raw_depth is None or raw_depth == "all":
                depth = None
            elif type(raw_depth) is int and raw_depth >= 0:
                depth = raw_depth
            else:
                raise ValueError("Depth must be a non-negative integer or 'all'")
            focus_id = payload.get("focus_id")
            if not isinstance(focus_id, str) or not focus_id:
                raise ValueError("Focus ID must be a nonempty string")
            incoming = payload.get("include_incoming", True)
            outgoing = payload.get("include_outgoing", True)
            if not isinstance(incoming, bool) or not isinstance(outgoing, bool):
                raise ValueError("Traversal direction flags must be booleans")
            return jsonify(analyzer.call_network_view(
                focus_id, depth=depth,
                include_incoming=incoming, include_outgoing=outgoing,
            ))
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/similarity/compare")
    def compare_similarity():
        payload = request.get_json(silent=True) or {}
        try:
            return jsonify(analyzer.compare(
                str(payload.get("left_id", "")),
                str(payload.get("right_id", "")),
                context_depth=int(payload.get("context_depth", 1)),
                distance_decay=float(payload.get("distance_decay", 0.5)),
                external_import_weight=float(payload.get("external_import_weight", 0.20)),
            ))
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/similarity/matrix")
    def similarity_matrix():
        payload = request.get_json(silent=True) or {}
        try:
            result = analyzer.similarity_matrix(
                context_depth=int(payload.get("context_depth", 1)),
                distance_decay=float(payload.get("distance_decay", 0.5)),
                external_import_weight=float(payload.get("external_import_weight", 0.20)),
                ordering=str(payload.get("ordering", "qualified_name")),
            )
            return jsonify(result.to_dict())
        except (KeyError, TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/similarity/matrix-window")
    def similarity_matrix_window():
        payload = request.get_json(silent=True) or {}
        try:
            return jsonify(analyzer.similarity_matrix_window(
                row_offset=int(payload.get('row_offset', 0)),
                row_limit=int(payload.get('row_limit', 25)),
                column_offset=int(payload.get('column_offset', 0)),
                column_limit=int(payload.get('column_limit', 25)),
                context_depth=int(payload.get('context_depth', 1)),
                distance_decay=float(payload.get('distance_decay', 0.5)),
                external_import_weight=float(payload.get('external_import_weight', 0.20)),
            ))
        except (KeyError, TypeError, ValueError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.post("/api/similarity/matrix.csv")
    def similarity_matrix_csv():
        """Stream the entire numerical matrix, even if the UI shows one window."""
        payload = request.get_json(silent=True) or {}
        try:
            settings = {
                'context_depth': int(payload.get('context_depth', 1)),
                'distance_decay': float(payload.get('distance_decay', 0.5)),
                'external_import_weight': float(payload.get('external_import_weight', 0.20)),
            }
            analyzer.similarity_config(**settings)  # validate before streaming
        except (TypeError, ValueError) as exc:
            return jsonify({'error': str(exc)}), 400
        response = Response(stream_with_context(analyzer.iter_similarity_matrix_csv(**settings)),
                            mimetype='text/csv; charset=utf-8')
        response.headers['Content-Disposition'] = 'attachment; filename="function_similarity_matrix.csv"'
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.post("/api/similarity/neighbors")
    def similarity_neighbors():
        payload = request.get_json(silent=True) or {}
        try:
            return jsonify(analyzer.similarity_neighbors(
                str(payload.get("function_id", "")),
                limit=int(payload["limit"]) if payload.get("limit") is not None else None,
                threshold=float(payload.get("threshold", 0.0)),
                context_depth=int(payload.get("context_depth", 1)),
                distance_decay=float(payload.get("distance_decay", 0.5)),
                external_import_weight=float(payload.get("external_import_weight", 0.20)),
            ))
        except (KeyError, TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/similarity/duplicates")
    def similarity_duplicates():
        payload = request.get_json(silent=True) or {}
        try:
            return jsonify(analyzer.duplicate_candidates(
                threshold=float(payload.get("threshold", 0.65)),
                limit=int(payload["limit"]) if payload.get("limit") is not None else None,
                factor_limit=int(payload["factor_limit"]) if payload.get("factor_limit") is not None else None,
                context_depth=int(payload.get("context_depth", 1)),
                distance_decay=float(payload.get("distance_decay", 0.5)),
                external_import_weight=float(payload.get("external_import_weight", 0.20)),
                include_source=True,
            ))
        except (KeyError, TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            app.logger.exception("Duplicate candidate analysis failed")
            return jsonify({"error": f"{type(exc).__name__}: {exc}"}), 500

    @app.post("/api/similarity/clusters")
    def similarity_clusters():
        payload = request.get_json(silent=True) or {}
        try:
            return jsonify(analyzer.clusters(
                k=int(payload.get("k", 3)),
                random_state=int(payload.get("random_state", 42)),
                context_depth=int(payload.get("context_depth", 1)),
                distance_decay=float(payload.get("distance_decay", 0.5)),
                external_import_weight=float(payload.get("external_import_weight", 0.20)),
                ordering=str(payload.get("ordering", "qualified_name")),
                common_factor_limit=int(payload["common_factor_limit"]) if payload.get("common_factor_limit") is not None else None,
            ))
        except (KeyError, TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            app.logger.exception("Similarity clustering failed")
            return jsonify({
                "error": f"{type(exc).__name__}: {exc}",
                "endpoint": "/api/similarity/clusters",
            }), 500

    @app.post("/api/refactor/move-function/preview")
    def preview():
        payload = request.get_json(silent=True) or {}
        try:
            return jsonify(analyzer.preview_function_move(
                str(payload.get("function_id", "")),
                str(payload.get("target_module_id", "")),
            ))
        except ValueError as exc:
            return jsonify({"valid": False, "error": str(exc)}), 400

    @app.post("/api/refactor/move-function/apply")
    def apply():
        payload = request.get_json(silent=True) or {}
        try:
            return jsonify(analyzer.apply_function_move(str(payload.get("plan_id", ""))))
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 409

    @app.post("/api/refactor/undo")
    def undo():
        try:
            return jsonify(analyzer.undo_last_move())
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 409

    app.extensions["code_analyzer"] = analyzer
    # Compatibility for code that inspected the old standalone Flask extension.
    app.extensions["repository_session_manager"] = analyzer._sessions
    notify_analysis("initial")
    return app


def main():
    parser = argparse.ArgumentParser(description="Run Codebase Catalog locally with Flask.")
    parser.add_argument("project_root", type=Path)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--no-gitignore", action="store_true")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    create_app(args.project_root, set(args.exclude), not args.no_gitignore).run(
        host=args.host,
        port=args.port,
        debug=args.debug,
    )


if __name__ == "__main__":
    main()
