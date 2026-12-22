"""Explicit directory analysis for the partial 1995 profile."""
import os
from pathlib import Path
from .analysis import analyze_file
from .dialect import analysis_config_from_dialect
from .cross_file_716_1995 import resolve_cross_file
from .program_representation_716_1995 import build_program_representation

_SUFFIXES = {".as", ".atl", ".atlas"}


def analyze_directory(directory, *, recursive=True):
    """Analyze a selected local directory. Symlinks are skipped."""
    root = Path(directory).absolute()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Expected a local non-symlink directory")
    root = root.resolve(strict=True)
    config = analysis_config_from_dialect({"profile": "ieee-716-1995"})
    sources, files, skipped = {}, [], []

    def onerror(error):
        raise error

    for current, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        current = Path(current)
        dirs.sort()
        for name in list(dirs):
            path = current / name
            if path.is_symlink():
                skipped.append({"path": path.relative_to(root).as_posix(), "reason": "symlink"})
                dirs.remove(name)
        if not recursive:
            dirs[:] = []
        for name in sorted(names):
            path = current / name
            if path.suffix.lower() not in _SUFFIXES:
                continue
            relative = path.relative_to(root).as_posix()
            if path.is_symlink() or not path.is_file():
                skipped.append({"path": relative, "reason": "not_regular_source"})
                continue
            path.resolve(strict=True).relative_to(root)
            result = analyze_file(path, config=config, max_bytes=None)
            evidence = result.standard_evidence()
            sources[relative] = evidence
            files.append({"path": relative,
                          "symbol_count": len(evidence["standard_symbol_table"]["symbols"]),
                          "diagnostic_count": len(evidence["standard_typed_ast"]["structural_diagnostics"])})
    return {"schema": "code-analyzer.atlas.ieee716-1995.directory@1",
            "status": "partial_directory_candidates", "files": files, "skipped": skipped,
            "cross_file": resolve_cross_file(sources),
            "program_representation": build_program_representation(sources), "linkage_verified": False}
