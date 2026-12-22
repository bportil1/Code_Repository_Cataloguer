"""Summarize the local 1995 rule inventory and synthetic fixture observations."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.coverage_716_1995 import coverage_ledger
from code_analyzer.language_providers._atlas_engine.grammar_716_1995 import inspect_grammar
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.reconciliation_716_1995 import reconcile_grammar

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests' / 'fixtures' / 'atlas95_suite'


def build_report():
    ledger = coverage_ledger()
    manifest = json.loads((FIXTURES / 'manifest.json').read_text(encoding='utf-8'))
    cfg = analysis_config_from_dialect({'profile': 'ieee-716-1995'})
    observed = defaultdict(list)
    unmatched = Counter()
    for case in manifest['cases']:
        source = (FIXTURES / case['file']).read_bytes().decode('utf-8')
        if case.get('line_endings') == 'crlf':
            source = source.replace('\n', '\r\n')
        parsed = parse_tokens(lex_source(source, config=cfg.lexer), config=cfg.parser)
        reconciliation = reconcile_grammar(inspect_grammar(parsed))
        for row in reconciliation['rules']:
            if row['observations']:
                observed[row['rule']].append(case['id'])
        for row in reconciliation['unmatched_observations']:
            unmatched[row['production']] += 1
    sections = defaultdict(Counter)
    rows = []
    for row in ledger['rows']:
        cases = observed.get(row['rule'], [])
        section = sections[row['section']]
        section['inventory'] += 1
        section['observed'] += bool(cases)
        rows.append({**row, 'observed_fixture_ids': cases})
    return {'schema': 'code-analyzer.atlas95-coverage-report@1',
            'reference': ledger['reference'], 'fixture_count': len(manifest['cases']),
            'sections': dict(sections), 'rows': rows,
            'unmatched_productions': dict(sorted(unmatched.items())),
            'grammar_conformance_verified': False}


def render_markdown(report):
    rows = report['rows']
    count = sum(bool(r['observed_fixture_ids']) for r in rows)
    lines = ['# ATLAS95 coverage report', '',
             'Generated from the local rule inventory and original synthetic fixtures.',
             'Regenerate with `PYTHONPATH=. python scripts/atlas95_coverage_report.py`.', '',
             f"Target: {report['reference']}. Inventory: {len(rows)} rule headers.",
             f"Fixtures: {report['fixture_count']}. Exact-name observations: {count} rules.",
             'Verified production conformance: 0 rules.', '',
             'An observation means a fixture produced a matching production name.',
             'It does not establish complete alternatives, grammar correctness or execution semantics.',
             'Some typed syntax observations use names absent from the inventory.',
             'Use `--json` for rule-level fixture IDs and unmatched production names.', '',
             '| Formal section | Inventory | Observed |',
             '| --- | ---: | ---: |']
    for section, counts in sorted(report['sections'].items(), key=lambda item: int(item[0].split('.')[-1])):
        lines.append(f"| {section} | {counts['inventory']} | {counts['observed']} |")
    lines.extend(['', '## Verification boundaries', '',
                  'AST, semantic-evidence and graph checks establish internal consistency for supported projections.',
                  'Cross-file binding for the 1995 profile remains unavailable.',
                  'Standalone core and host-contract checks have local commands in USER_MANUAL.md.',
                  'Live PAH, interactive browser acceptance and full IEEE conformance remain unverified.', ''])
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true', help='Include rule-level evidence as JSON')
    args = parser.parse_args()
    report = build_report()
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else render_markdown(report), end='\n' if args.json else '')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
