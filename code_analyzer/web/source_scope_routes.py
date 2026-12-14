"""Local scope analysis and revision-scoped source index queries."""
from code_analyzer.language_providers.inventory import resolve_source_scope


def register_source_scope_routes(app, analyzer, *, extra_excludes=(), use_gitignore=True):
    from flask import jsonify, request
    from code_analyzer.source_index import SourceIndex, SourceIndexError

    def index(root):
        return SourceIndex(root, extra_excludes=extra_excludes, use_gitignore=use_gitignore)

    @app.post('/api/source-scope/resolve')
    def resolve():
        try:
            return jsonify(resolve_source_scope(analyzer.project_root, request.get_json(silent=True),
                                               extra_excludes=extra_excludes, use_gitignore=use_gitignore))
        except (ValueError, OSError, TypeError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.post('/api/source-scope/analyze')
    def analyze():
        from code_analyzer.group_analysis import analyze_and_index_group
        from code_analyzer.language_providers.navigation import SourceChangedError
        try:
            return jsonify(analyze_and_index_group(index(analyzer.project_root), request.get_json(silent=True)))
        except SourceChangedError as exc:
            return jsonify({'error': str(exc)}), 409
        except (ValueError, OSError, TypeError, RecursionError, OverflowError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.post('/api/source-index/group-query')
    def query_group():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Expected query object'}), 400
        try:
            params = dict(data)
            action = params.pop('action', 'lookup')
            source_index = index(analyzer.project_root)
            if action == 'revisions':
                result = source_index.group_revisions(**params)
            elif action == 'snapshot':
                result = source_index.load_group_snapshot(**params)
            elif action == 'audit':
                result = source_index.audit_group_snapshot(**params)
            elif action == 'status':
                result = source_index.group_status(**params)
            elif action == 'relationships':
                result = source_index.lookup_relationships(**params)
            elif action == 'traverse':
                result = source_index.traverse_relationships(**params)
            elif action == 'lookup':
                result = source_index.lookup_group(**params)
            else:
                raise ValueError('Unknown group index action')
            return jsonify(result)
        except SourceIndexError as exc:
            return jsonify({'error': str(exc)}), 409
        except (ValueError, OSError, TypeError, OverflowError) as exc:
            return jsonify({'error': str(exc)}), 400
