"""Read-only, explicit Python AST analysis; existing catalog routes are unchanged."""
from hashlib import sha256
import json
from pathlib import Path

from code_analyzer.language_providers.inventory import python_files
from code_analyzer.language_providers.navigation import (
    SourceChangedError, build_python_syntax_snapshot, verify_source_revision,
)
from code_analyzer.syntax_tree_presentation import syntax_tree_graph_view


def python_syntax_response(relative, root):
    snapshot, source = build_python_syntax_snapshot(relative, root)
    tree = snapshot['provider_artifact']['structural_ast']
    identity = [snapshot['provider_id'], snapshot['relative_path'], snapshot['source_sha256'], tree['configuration']]
    revision = sha256(json.dumps(identity, sort_keys=True).encode('utf-8')).hexdigest()
    return {"ok": True, "snapshot": snapshot,
            "ast_graph_view": syntax_tree_graph_view(tree, relative_path=snapshot['relative_path'], source_revision=revision),
            "source_view": source}


def register_python_syntax_routes(app, analyzer, *, extra_excludes=(), use_gitignore=True):
    from flask import jsonify, request

    @app.get('/api/python-syntax/files')
    def inventory():
        try:
            offset = int(request.args.get('offset', '0'))
            limit = int(request.args.get('limit', '100'))
            if offset < 0 or limit < 1:
                raise ValueError('Invalid Python file inventory parameters')
            root = analyzer.project_root
            paths = python_files(root, query=request.args.get('q', ''), extra_excludes=extra_excludes, use_gitignore=use_gitignore)
            return jsonify({"schema": "code-analyzer.python-files@1", "repository": root.name,
                            "paths": paths[offset:offset+limit], "offset": offset, "limit": limit,
                            "total": len(paths), "has_more": offset+limit < len(paths)})
        except (ValueError, OSError, TypeError) as exc:
            return jsonify({'error': str(exc)}), 400

    def selected_path(data):
        if not isinstance(data, dict) or not isinstance(data.get('path'), str) or Path(data['path']).suffix.lower() != '.py':
            raise ValueError('Select a repository-relative Python .py file')
        return data['path']

    @app.post('/api/python-syntax/analyze')
    def analyze():
        try:
            data = request.get_json(silent=True)
            relative = selected_path(data)
            if 'dialect' in data:
                raise ValueError('ATLAS parser settings do not apply to Python')
            return jsonify(python_syntax_response(relative, analyzer.project_root))
        except SourceChangedError as exc:
            return jsonify({'error': str(exc)}), 409
        except (ValueError, OSError, RecursionError, OverflowError) as exc:
            return jsonify({'error': str(exc)}), 400
        except Exception:
            app.logger.exception('Python AST analysis failed')
            return jsonify({'error': 'Python AST analysis failed; check local server logs'}), 500

    @app.post('/api/python-syntax/verify-source')
    def verify():
        try:
            data = request.get_json(silent=True)
            relative = selected_path(data)
            digest = data.get('source_sha256')
            verify_source_revision(relative, analyzer.project_root, digest)
            return jsonify({'relative_path': Path(relative).as_posix(), 'source_sha256': digest})
        except (SourceChangedError, FileNotFoundError):
            return jsonify({'error': 'Source changed or disappeared; analyze again'}), 409
        except (ValueError, OSError) as exc:
            return jsonify({'error': str(exc)}), 400
