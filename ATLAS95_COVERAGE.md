# ATLAS95 coverage report

Generated from the local rule inventory and original synthetic fixtures.
Regenerate with `PYTHONPATH=. python scripts/atlas95_coverage_report.py`.

Target: IEEE Std 716-1995 (R2011). Inventory: 426 rule headers.
Fixtures: 11. Exact-name observations: 12 rules.
Verified production conformance: 0 rules.

An observation means a fixture produced a matching production name.
It does not establish complete alternatives, grammar correctness or execution semantics.
Some typed syntax observations use names absent from the inventory.
Use `--json` for rule-level fixture IDs and unmatched production names.

| Formal section | Inventory | Observed |
| --- | ---: | ---: |
| 18.6.1 | 4 | 0 |
| 18.6.2 | 4 | 2 |
| 18.6.3 | 103 | 4 |
| 18.6.4 | 2 | 0 |
| 18.6.5 | 9 | 1 |
| 18.6.6 | 12 | 1 |
| 18.6.7 | 27 | 4 |
| 18.6.8 | 32 | 0 |
| 18.6.9 | 14 | 0 |
| 18.6.10 | 14 | 0 |
| 18.6.11 | 85 | 0 |
| 18.6.12 | 18 | 0 |
| 18.6.13 | 46 | 0 |
| 18.6.14 | 8 | 0 |
| 18.6.15 | 6 | 0 |
| 18.6.16 | 18 | 0 |
| 18.6.17 | 1 | 0 |
| 18.6.18 | 2 | 0 |
| 18.6.19 | 12 | 0 |
| 18.6.20 | 4 | 0 |
| 18.6.21 | 5 | 0 |

## Verification boundaries

AST, semantic-evidence and graph checks establish internal consistency for supported projections.
Cross-file binding for the 1995 profile remains unavailable.
Standalone core and host-contract checks have local commands in USER_MANUAL.md.
Live PAH, interactive browser acceptance and full IEEE conformance remain unverified.
