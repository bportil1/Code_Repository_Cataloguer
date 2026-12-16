from __future__ import annotations

from pathlib import Path

from code_analyzer.browser_policy import render_catalog_page
from code_analyzer.atlas_profile_options import render_standard_profile_options

from .catalog_builder import build_catalog


WEB_ROOT = Path(__file__).resolve().parents[1] / "web"


def build_report(
    project_root: Path,
    output_path: Path,
    extra_excludes: set[str] | None = None,
    use_gitignore: bool = True,
) -> Path:
    catalog = build_catalog(
        project_root=project_root,
        extra_excludes=extra_excludes,
        use_gitignore=use_gitignore,
    )

    template = (WEB_ROOT / "templates" / "report.html").read_text(
        encoding="utf-8"
    )
    template = render_standard_profile_options(template)
    css = (WEB_ROOT / "static" / "catalog.css").read_text(
        encoding="utf-8"
    )
    javascript = (WEB_ROOT / "static" / "catalog.js").read_text(
        encoding="utf-8"
    )
    html, _ = render_catalog_page(
        template, css=css, scripts=[javascript], catalog=catalog.to_dict(),
        static_export=True,
    )

    output = output_path.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return output
