"""Render local, registered standard editions in the existing dialect selector."""
from html import escape
from code_analyzer.language_providers._atlas_engine.standard_profiles import IEEE_716_1995

from code_analyzer.language_providers._atlas_engine.standard_profiles import standard_catalog

_START = '<!-- ATLAS_STANDARD_OPTIONS_START -->'
_END = '<!-- ATLAS_STANDARD_OPTIONS_END -->'


def render_standard_profile_options(template: str) -> str:
    # The template has a static fallback for source inspection. The served UI
    # derives executable options from the same registry as the analysis API.
    if template.count(_START) != 1 or template.count(_END) != 1:
        raise ValueError('ATLAS standard selector markers missing or duplicated')
    before, _, rest = template.partition(_START)
    _, end, after = rest.partition(_END)
    if not end:
        raise ValueError('ATLAS standard selector markers out of order')
    catalog = standard_catalog()
    options = '\n'.join(
        f'              <option value="{escape(row["id"], quote=True)}" data-standard-profile="true"'
        + (' selected' if row["id"] == IEEE_716_1995 else '') + '>'
        f'{escape(row["label"])}</option>'
        for row in catalog['profiles'] if row['selectable']
    )
    return before + _START + '\n' + options + '\n              ' + _END + after
