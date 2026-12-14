"""Local provider file discovery; pagination belongs to the caller."""
from __future__ import annotations

import os
from pathlib import Path

ATLAS_SUFFIXES = frozenset({".as", ".atl", ".atlas"})
EXCLUDED_DIRS = frozenset({
    ".git", ".hg", ".svn", ".venv", "venv", "__pycache__", "node_modules",
    "build", "dist", ".mypy_cache", ".pytest_cache", ".tox",
})


def atlas_files(root: str | Path, *, query: str = "") -> list[str]:
    return _source_files(root, ATLAS_SUFFIXES, query=query)


def python_files(root: str | Path, *, query: str = "", extra_excludes=(), use_gitignore=True) -> list[str]:
    from code_analyzer.catalog.scanner import DEFAULT_EXCLUDES, is_ignored, read_gitignore
    base = Path(root).resolve(strict=True)
    excludes = DEFAULT_EXCLUDES | set(extra_excludes or ())
    ignore_file = base / ".gitignore"
    rules = read_gitignore(base) if use_gitignore and not ignore_file.is_symlink() and ignore_file.is_file() else []
    return _source_files(base, {".py"}, query=query, ignored=lambda path: is_ignored(path, base, excludes, rules))


def _source_files(root, suffixes, *, query="", ignored=lambda path: False) -> list[str]:
    """Discover actual provider sources under the currently selected repository.

    Do not follow symlinked directories/files or walk dependency/build folders.
    Paths are returned relative to the active root, never absolute.
    """
    base = Path(root).resolve(strict=True)
    if not base.is_dir():
        raise ValueError("Repository root must be a directory")
    needle = str(query).strip().lower()
    result: list[str] = []
    for current, dirs, files in os.walk(base, topdown=True, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS
                         and not d.startswith(".")
                         and not (Path(current) / d).is_symlink()
                         and not ignored(Path(current) / d))
        for filename in files:
            if Path(filename).suffix.lower() not in suffixes:
                continue
            entry = Path(current) / filename
            if entry.is_symlink() or not entry.is_file() or ignored(entry):
                continue
            relative = entry.relative_to(base).as_posix()
            if needle and needle not in relative.lower():
                continue
            result.append(relative)
    return sorted(result, key=str.casefold)
