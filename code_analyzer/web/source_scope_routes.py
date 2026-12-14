"""Read-only scope resolution for the active standalone repository."""
from code_analyzer.language_providers.inventory import resolve_source_scope


def register_source_scope_routes(app, analyzer, *, extra_excludes=(), use_gitignore=True):
    from flask import jsonify, request

    @app.post('/api/source-scope/resolve')
    def resolve():
        try:
            return jsonify(resolve_source_scope(analyzer.project_root, request.get_json(silent=True),
                                               extra_excludes=extra_excludes, use_gitignore=use_gitignore))
        except (ValueError, OSError, TypeError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.post('/api/source-scope/analyze')
    def analyze():
        from code_analyzer.group_analysis import analyze_source_group
        from code_analyzer.language_providers.navigation import SourceChangedError
        try:
            return jsonify(analyze_source_group(analyzer.project_root, request.get_json(silent=True),
                                               extra_excludes=extra_excludes, use_gitignore=use_gitignore))
        except SourceChangedError as exc:
            return jsonify({'error': str(exc)}), 409
        except (ValueError, OSError, TypeError, RecursionError, OverflowError) as exc:
            return jsonify({'error': str(exc)}), 400
