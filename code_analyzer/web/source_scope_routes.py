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
