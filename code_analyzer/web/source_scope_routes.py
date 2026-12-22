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
    def analyze_source_scope():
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

    @app.post('/api/source-scope/export')
    def export_scope():
        from tempfile import TemporaryFile
        from code_analyzer.structured_export import export_group
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) - {'revision', 'snapshot_id', 'allow_historical'}:
            return jsonify({'error': 'Expected revision, snapshot identity and optional historical flag'}), 400
        output = None
        try:
            # An anonymous temporary file avoids repository writes and allows
            # the response to stream the finished archive from local storage.
            output = TemporaryFile(mode='w+b')
            manifest = export_group(index(analyzer.project_root), destination=output, **data)
            output.seek(0)
            from flask import send_file
            response = send_file(output, mimetype='application/zip', as_attachment=True,
                download_name=f"code-analysis-{manifest['snapshot_id']}.zip", max_age=0)
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Code-Analysis-Snapshot'] = manifest['snapshot_id']
            response.headers['X-Code-Analysis-State'] = manifest['status']['state']
            response.call_on_close(output.close)
            output = None  # response owns the stream
            return response
        except SourceIndexError as exc:
            return jsonify({'error': str(exc)}), 409
        except (ValueError, OSError, TypeError, OverflowError, RecursionError) as exc:
            return jsonify({'error': str(exc)}), 400
        finally:
            if output is not None:
                output.close()

    @app.post('/api/source-scope/export-canonical')
    def export_canonical_scope():
        from tempfile import TemporaryFile
        from flask import send_file
        from code_analyzer.structured_export import export_canonical_group
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) - {'revision', 'snapshot_id', 'allow_historical'}:
            return jsonify({'error': 'Expected revision, snapshot identity and optional historical flag'}), 400
        output = None
        try:
            output = TemporaryFile(mode='w+b')
            manifest = export_canonical_group(index(analyzer.project_root), destination=output, **data)
            output.seek(0)
            response = send_file(output, mimetype='application/json', as_attachment=True,
                download_name=f"code-analysis-{data['snapshot_id']}.json", max_age=0)
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Code-Analysis-Snapshot'] = data['snapshot_id']
            response.headers['X-Code-Analysis-State'] = manifest['verification']['status']['state']
            response.call_on_close(output.close)
            output = None
            return response
        except SourceIndexError as exc:
            return jsonify({'error': str(exc)}), 409
        except (ValueError, OSError, TypeError, OverflowError, RecursionError) as exc:
            return jsonify({'error': str(exc)}), 400
        finally:
            if output is not None:
                output.close()

    @app.post('/api/source-scope/verify-cross-file')
    def verify_cross_file():
        from code_analyzer.cross_file_verification import verify_cross_file_snapshot
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) - {'revision', 'snapshot_id', 'allow_historical'}:
            return jsonify({'error': 'Expected revision, snapshot identity and optional historical flag'}), 400
        try:
            return jsonify(verify_cross_file_snapshot(index(analyzer.project_root), **data))
        except SourceIndexError as exc:
            return jsonify({'error': str(exc)}), 409
        except (ValueError, OSError, TypeError, OverflowError, RecursionError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.post('/api/source-scope/revision-compatibility')
    def revision_compatibility():
        from code_analyzer.revision_compatibility import inspect_retained_compatibility
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) - {'revision', 'snapshot_id', 'allow_historical'}:
            return jsonify({'error': 'Expected revision, snapshot identity and optional historical flag'}), 400
        try:
            return jsonify(inspect_retained_compatibility(index(analyzer.project_root), **data))
        except SourceIndexError as exc:
            return jsonify({'error': str(exc)}), 409
        except (ValueError, OSError, TypeError, OverflowError, RecursionError) as exc:
            return jsonify({'error': str(exc)}), 400
