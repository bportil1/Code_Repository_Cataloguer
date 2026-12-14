"""Local-resource boundary for Code Analyzer's live and exported reports.

There is no external-service executor in Code Analyzer. The browser does not
need external origins even when the PAH host permits external operations.
This is a document resource policy, not a process/network sandbox.
"""
from __future__ import annotations

import json
import re
import secrets
from collections.abc import Iterable, Mapping
from html import escape
from typing import Any


def render_catalog_page(
    template: str,
    *,
    css: str,
    scripts: Iterable[str],
    catalog: Mapping[str, Any],
    controls: str = "",
    static_export: bool = False,
) -> tuple[str, str]:
    """Render trusted UI assets plus untrusted catalog data in one pass.

    Each document receives a fresh script nonce. Same-origin module imports
    and API calls remain available for the live application; exported reports
    do not need API connections. Inline styles and blob images are required
    by the graph and table renderers and PNG export.
    """
    nonce = secrets.token_urlsafe(24)
    script_tag = f'<script nonce="{nonce}">'
    policy = "; ".join((
        "default-src 'none'",
        f"script-src 'self' 'nonce-{nonce}'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' blob: data:",
        "font-src 'self'",
        "connect-src 'none'" if static_export else "connect-src 'self'",
        "form-action 'none'" if static_export else "form-action 'self'",
        "base-uri 'none'",
        "object-src 'none'",
        "frame-src 'none'",
        "worker-src 'none'",
    ))
    # Escape every '<', not merely closing tags: source comments can otherwise
    # put the HTML parser into a script double-escaped state. JSON decoding
    # restores the original source text without losing any evidence.
    data = json.dumps(catalog, ensure_ascii=False).replace("<", "\\u003c")
    script_blocks = "\n".join(f"{script_tag}\n{script}\n</script>" for script in scripts)
    replacements = {
        "/*__CATALOG_CSS__*/": css,
        "/*__CATALOG_DATA__*/": data,
        "<script>\n/*__CATALOG_JS__*/\n  </script>": script_blocks,
        "<script>": script_tag,
        "</main>": "</main>\n" + controls,
    }
    if static_export:
        # HTTP headers do not travel with a standalone HTML file. The meta
        # policy must precede all resource elements in the trusted template.
        replacements["<head>"] = (
            '<head>\n  <meta http-equiv="Content-Security-Policy" content="'
            + escape(policy, quote=True) + '">\n  <meta name="referrer" content="no-referrer">'
        )
    # Substitute only template tokens, never text inside catalog data or
    # already-inserted assets. An analyzed file may contain these same tokens.
    pattern = re.compile("|".join(re.escape(key) for key in sorted(replacements, key=len, reverse=True)))
    return pattern.sub(lambda match: replacements[match.group(0)], template), policy
