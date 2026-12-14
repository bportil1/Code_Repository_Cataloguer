"""UCA-09: read-only, source-revision-aware navigation projections.

The default projection remains navigation-only. Explicit artifact access preserves
provider-owned evidence without changing the Python index or semantic claims.
"""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import os
import stat

from .contracts import CONTRACT_VERSION
from .atlas_registry import atlas_enabled_registry

NAVIGATION_SCHEMA = "code-analyzer.provider-navigation@1"


class SourceChangedError(ValueError):
    """Source changed while its provider analysis was being prepared."""


def _verified_source_read(path: Path, root: Path, *, capture: bool = False) -> tuple[str, bytes | None]:
    """Read a local source without following symlink components.

    The registry separately checks containment; avoid trusting path strings
    after verification. This is a streamed identity check, not an immutable
    filesystem snapshot against an uncooperative concurrent writer.
    """
    relative = path.relative_to(root)
    if not relative.parts or '..' in relative.parts:
        raise ValueError("Invalid source path")
    flags = os.O_RDONLY | getattr(os, 'O_CLOEXEC', 0)
    nofollow = getattr(os, 'O_NOFOLLOW', None)
    directory = getattr(os, 'O_DIRECTORY', None)
    if nofollow is None or directory is None or os.open not in os.supports_dir_fd:
        raise OSError("Descriptor-safe source verification is unavailable")
    parent_fd = os.open(root, flags | directory | nofollow)
    try:
        for component in relative.parts[:-1]:
            fd = os.open(component, flags | directory | nofollow, dir_fd=parent_fd)
            os.close(parent_fd)
            parent_fd = fd
        fd = os.open(relative.parts[-1], flags | nofollow | getattr(os, 'O_NONBLOCK', 0), dir_fd=parent_fd)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Unsupported source type")
            digest = sha256()
            length = 0
            content = bytearray() if capture else None
            while True:
                block = os.read(fd, 65536)
                if not block:
                    break
                length += len(block)
                digest.update(block)
                if content is not None:
                    content.extend(block)
            after = os.fstat(fd)
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise SourceChangedError("Source changed during fingerprinting")
            if length != before.st_size:
                raise SourceChangedError('Source size changed during fingerprinting')
            current = os.stat(relative.parts[-1], dir_fd=parent_fd, follow_symlinks=False)
            if (current.st_dev, current.st_ino) != (after.st_dev, after.st_ino):
                raise SourceChangedError('Source replaced during fingerprinting')
            return digest.hexdigest(), bytes(content) if content is not None else None
        finally:
            os.close(fd)
    finally:
        os.close(parent_fd)


def _verified_source_digest(path: Path, root: Path) -> str:
    return _verified_source_read(path, root)[0]


def verify_source_revision(source: str | Path, repository_root: str | Path,
                           expected_sha256: str, *, capture: bool = False) -> bytes | None:
    """Verify a repository-relative source, optionally returning exactly the hashed bytes."""
    root = Path(repository_root).resolve(strict=True)
    relative = Path(source)
    if relative.is_absolute() or not relative.parts or '..' in relative.parts:
        raise ValueError("Expected repository-relative source path")
    if (not isinstance(expected_sha256, str) or len(expected_sha256) != 64
            or any(c not in '0123456789abcdef' for c in expected_sha256)):
        raise ValueError("Expected lowercase SHA-256 source revision")
    digest, content = _verified_source_read(root / relative, root, capture=capture)
    if digest != expected_sha256:
        raise SourceChangedError("Source revision changed; analyze the file again")
    return content


def build_navigation_snapshot(source: str | Path, repository_root: str | Path,
                              *, include_provider_artifact: bool = False, atlas_config=None) -> dict:
    """Analyze one explicitly selected source and return navigation data and optional complete local evidence.

    This opt-in function never edits source files or publishes an artifact.
    It preserves provider confidence, so ATLAS candidates are not upgraded to
    verified semantic statements.
    """
    root = Path(repository_root).resolve(strict=True)
    relative = Path(source)
    if relative.is_absolute() or not relative.parts or '..' in relative.parts:
        raise ValueError("Expected repository-relative source path")
    target = root / relative
    registry = atlas_enabled_registry(atlas_config) if atlas_config is not None else atlas_enabled_registry()
    provider = registry.provider_for(relative)
    if provider is None:
        raise ValueError("No registered provider for source extension")
    if atlas_config is not None and provider.descriptor.language != "atlas":
        raise ValueError("ATLAS settings apply only to ATLAS sources")
    first = _verified_source_digest(target, root)
    result = registry.analyze(target, root)
    second = _verified_source_digest(target, root)
    if first != second:
        raise SourceChangedError("Source revision changed during analysis")
    return _navigation_projection(result, provider, second, include_provider_artifact)


def build_python_syntax_snapshot(source: str | Path, repository_root: str | Path) -> tuple[dict, dict]:
    """Analyze exactly the descriptor-verified bytes, not a second source read."""
    from .python_provider import PythonLanguageProvider
    from .python_syntax import decode_python_source
    root = Path(repository_root).resolve(strict=True)
    relative = Path(source)
    if relative.is_absolute() or not relative.parts or '..' in relative.parts or relative.suffix.lower() != '.py':
        raise ValueError("Expected repository-relative Python source path")
    digest, raw = _verified_source_read(root / relative, root, capture=True)
    try:
        text, encoding = decode_python_source(raw)
    except (SyntaxError, UnicodeError, LookupError) as exc:
        raise ValueError(f"Python source decoding failed: {exc}") from exc
    provider = PythonLanguageProvider()
    result = provider.analyze_syntax(text, relative.as_posix())
    verify_source_revision(relative, root, digest)
    snapshot = _navigation_projection(result, provider, digest, True)
    return snapshot, {"relative_path": relative.as_posix(), "source_sha256": digest,
                      "encoding": encoding, "text": text}


def _navigation_projection(result, provider, second: str, include_provider_artifact: bool) -> dict:
    if result.contract_version != CONTRACT_VERSION:
        raise ValueError("Incompatible provider result")
    nodes = []
    ids = set()
    for item in result.items:
        if item.item_id in ids or not item.item_id:
            raise ValueError("Duplicate or empty structural node id")
        ids.add(item.item_id)
        if (item.relative_path != result.relative_path or
                not isinstance(item.line_start,int) or isinstance(item.line_start,bool) or
                not isinstance(item.line_end,int) or isinstance(item.line_end,bool) or
                item.line_start < 1 or item.line_end < item.line_start):
            raise ValueError("Invalid structural item source span")
        nodes.append({"id":item.item_id,"kind":item.kind,"name":item.name,
                      "relative_path":item.relative_path,"start_line":item.line_start,
                      "end_line":item.line_end,"parent_id":item.parent_id,
                      "confidence":item.confidence})
    for node in nodes:
        if node['parent_id'] is not None and node['parent_id'] not in ids:
            # ATLAS graphs may contain nonhierarchical relationships: do not
            # synthesize parents from graph edges.
            raise ValueError("Unknown hierarchy parent")
    snapshot = {
        "schema": NAVIGATION_SCHEMA,
        "provider_contract": CONTRACT_VERSION,
        "provider_id": result.provider_id,
        "language": result.language,
        "capabilities": asdict(provider.descriptor.capabilities),
        "relative_path": result.relative_path,
        "source_sha256": second,
        "source_revision_verified": True,
        "items": nodes,
        "diagnostics": list(result.diagnostics),
        "semantics_verified": provider.descriptor.capabilities.semantic,
        "provenance_note": "Source bytes matched before and after local parsing; no immutable snapshot guarantee",
    }
    if include_provider_artifact:
        snapshot["provider_artifact"] = dict(result.provider_artifact)
        snapshot["artifact_policy"] = "local_only_may_contain_source_fragments"
    return snapshot
