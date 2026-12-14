"""Provider-aware local source discovery and explicit analysis-scope manifests.

Inventory is not a content snapshot: parsing must independently verify each file.
"""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath

from code_analyzer.catalog.scanner import DEFAULT_EXCLUDES, is_ignored, read_gitignore
from .atlas_registry import atlas_enabled_registry

ATLAS_SUFFIXES = frozenset({".as", ".atl", ".atlas"})
EXCLUDED_DIRS = frozenset({
    ".git", ".hg", ".svn", ".venv", "venv", "__pycache__", "node_modules",
    "build", "dist", ".mypy_cache", ".pytest_cache", ".tox",
})


def _sort_key(path: str):
    return path.casefold(), path


def _relative(value, *, directory=False):
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError("Expected a repository-relative POSIX path")
    if directory and value == ".":
        return value
    path = PurePosixPath(value)
    if (path.is_absolute() or not path.parts or ".." in path.parts
            or path.as_posix() != value):
        raise ValueError("Expected a canonical repository-relative path")
    return value


def provider_inventory(root, *, language=None, extra_excludes=(), use_gitignore=True):
    """Walk once for registered providers; do not follow symlinks.

    Reuse the catalog's root ignore policy. Directory inventory includes empty
    eligible directories so an empty scope is distinct from an invalid one.
    """
    base = Path(root).resolve(strict=True)
    if not base.is_dir():
        raise ValueError("Repository root must be a directory")
    registry = atlas_enabled_registry()
    languages = {d.language for d in registry.descriptors()}
    if language is not None and language not in languages:
        raise ValueError("Unsupported analysis language")
    excludes = DEFAULT_EXCLUDES | EXCLUDED_DIRS | set(extra_excludes or ())
    ignore_file = base / ".gitignore"
    rules = read_gitignore(base) if use_gitignore and not ignore_file.is_symlink() and ignore_file.is_file() else []
    files = []
    directories = ["."]

    def fail(error):
        raise error

    for current, dirs, names in os.walk(base, topdown=True, followlinks=False, onerror=fail):
        current = Path(current)
        if current != base and current.is_symlink():
            raise ValueError("Source directory changed during inventory")
        dirs[:] = sorted((d for d in dirs if not d.startswith(".")
                         and not (current / d).is_symlink()
                         and not is_ignored(current / d, base, excludes, rules)), key=_sort_key)
        directories.extend((current / d).relative_to(base).as_posix() for d in dirs)
        for name in names:
            entry = current / name
            provider = registry.provider_for(entry)
            if provider is None or (language is not None and provider.descriptor.language != language):
                continue
            if entry.is_symlink() or not entry.is_file() or is_ignored(entry, base, excludes, rules):
                continue
            files.append({"path": entry.relative_to(base).as_posix(),
                          "language": provider.descriptor.language,
                          "provider_id": provider.descriptor.provider_id})
    files.sort(key=lambda row: _sort_key(row["path"]))
    return {"files": files, "directories": sorted(directories, key=_sort_key)}


def _paths(root, language, *, query="", **options):
    needle = str(query).strip().casefold()
    return [row["path"] for row in provider_inventory(root, language=language, **options)["files"]
            if not needle or needle in row["path"].casefold()]


def atlas_files(root, *, query="", extra_excludes=(), use_gitignore=True):
    return _paths(root, "atlas", query=query, extra_excludes=extra_excludes, use_gitignore=use_gitignore)


def python_files(root, *, query="", extra_excludes=(), use_gitignore=True):
    return _paths(root, "python", query=query, extra_excludes=extra_excludes, use_gitignore=use_gitignore)


def resolve_source_scope(root, scope, *, extra_excludes=(), use_gitignore=True):
    """Resolve an explicit scope, independent of list filters or page size.

    Reject unavailable explicit members rather than silently shrinking the scope.
    The selection ID identifies membership, not the source bytes or a parse run.
    """
    if not isinstance(scope, dict):
        raise ValueError("Scope must be an object")
    mode, language = scope.get("mode"), scope.get("language")
    if mode not in ("single", "multiple", "directory", "recursive", "repository"):
        raise ValueError("Unsupported source scope mode")
    if not isinstance(language, str):
        raise ValueError("Select an analysis language")
    expected = {"mode", "language"} | ({"paths"} if mode in ("single", "multiple") else
        {"directory"} if mode in ("directory", "recursive") else set())
    if set(scope) != expected:
        raise ValueError("Unexpected or missing scope fields")
    base = Path(root).resolve(strict=True)
    inventory = provider_inventory(base, language=language, extra_excludes=extra_excludes, use_gitignore=use_gitignore)
    rows = inventory["files"]
    normalized = {"mode": mode, "language": language}
    if mode in ("single", "multiple"):
        paths = scope["paths"]
        if not isinstance(paths, list) or not paths or (mode == "single" and len(paths) != 1):
            raise ValueError("Select exactly one file" if mode == "single" else "Select at least one file")
        paths = [_relative(path) for path in paths]
        if len(set(paths)) != len(paths):
            raise ValueError("Duplicate selected source paths")
        available = {row["path"]: row for row in rows}
        missing = [path for path in paths if path not in available]
        if missing:
            raise ValueError("Selected sources are unavailable, excluded or incompatible: " + ", ".join(missing))
        normalized["paths"] = sorted(paths, key=_sort_key)
        rows = [available[path] for path in normalized["paths"]]
    elif mode in ("directory", "recursive"):
        directory = _relative(scope["directory"], directory=True)
        if directory not in inventory["directories"]:
            raise ValueError("Selected directory is unavailable or excluded")
        normalized["directory"] = directory
        if mode == "directory":
            rows = [row for row in rows if PurePosixPath(row["path"]).parent.as_posix() == directory]
        elif directory != ".":
            rows = [row for row in rows if row["path"].startswith(directory + "/")]
    identity = {"repository": str(base), "scope": normalized, "files": rows}
    digest = sha256(json.dumps(identity, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()
    return {"schema": "code-analyzer.source-scope@1", "repository": base.name,
            "scope": normalized, "selection_id": digest, "files": rows,
            "file_count": len(rows), "content_verified": False}
