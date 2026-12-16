"""Dependency-free PAH runtime adapter for embedded and independent Code Analyzer access.

The host owns child process supervision, ports, and lifecycle. Code Analyzer
owns repository selection, analysis, source-index caches and source changes.
Neither the adapter nor the core scientific code imports PAH packages.
"""
from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
import sys
from typing import Any, Mapping


def _value(context: Any, name: str) -> Any:
    if isinstance(context, Mapping):
        return context.get(name)
    return getattr(context, name, None)


def _selected_repository(context: Any) -> Path:
    """Use the explicit repository binding, never the supervisor's cwd.

    A research workspace's repository resource is authoritative when provided;
    `project_root` is the compatibility fallback for older PAH contexts.
    """
    resources = _value(context, "resources")
    root = resources.get("repository") if isinstance(resources, Mapping) else None
    if root is None:
        root = _value(context, "project_root")
    if root is None or not str(root).strip():
        raise ValueError("Code Analyzer requires a selected repository resource or project_root")
    path = Path(root).expanduser().resolve(strict=True)
    if not path.is_dir():
        raise ValueError(f"Code Analyzer repository is not a directory: {path}")
    return path


class CodeAnalyzerRuntimeAdapter:
    module_id = "code_analyzer"

    def status(self, *, context: Any = None) -> dict[str, Any]:
        available = find_spec("flask") is not None
        try:
            root = _selected_repository(context)
            error = None
        except (OSError, ValueError) as exc:
            root = None
            error = str(exc)
        return {
            "module_id": self.module_id,
            "available": available,
            "running": False,  # PAH tracks independently launched children.
            "launchable": available and root is not None,
            "presentation": "host_surface",
            "message": (
                "Code Analyzer UI requires Flask." if not available else error or
                "Open Code Analyzer in the current PAH window. "
                "A separate instance is optional."
            ),
            "metadata": {"surface": "analysis"},
        }

    def launch(self, *, context: Any = None, detached: bool = False) -> dict[str, Any]:
        """Return the existing hosted surface; only PAH may supervise children."""
        status = self.status(context=context)
        if not status["launchable"]:
            return {"module_id": self.module_id, "launched": False, "message": status["message"]}
        if detached:
            return {
                "module_id": self.module_id,
                "launched": False,
                "message": "Detached access requires the PAH managed instance launch route.",
            }
        return {
            "module_id": self.module_id,
            "launched": True,
            "presentation": "host_surface",
            "surface": "analysis",
        }

    def shutdown(self, *, context: Any = None) -> None:
        # PAH's supervisor stops processes by their unique instance identity.
        return None

    def process_launch_spec(self, *, context: Any = None) -> dict[str, Any]:
        if find_spec("flask") is None:
            raise RuntimeError("Independent Code Analyzer UI requires Flask (install the 'web' extra)")
        root = _selected_repository(context)
        return {
            "command": [sys.executable, "-m", "code_analyzer.process_ui"],
            "env": {"CODE_ANALYZER_INITIAL_REPOSITORY": str(root)},
            "requested_port": 0,
            "ui_path": "/",
        }


def create_runtime_adapter() -> CodeAnalyzerRuntimeAdapter:
    """Return a fresh, bound adapter for the ``pah.runtimes`` entry point.

    Runtime registration must not publish a Python class with unbound instance
    descriptors; this factory also supports older PAH hosts that treat a
    callable entry point as a no-argument constructor.
    """
    return CodeAnalyzerRuntimeAdapter()
