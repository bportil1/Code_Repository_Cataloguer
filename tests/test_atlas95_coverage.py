from code_analyzer.language_providers._atlas_engine.coverage_716_1995 import coverage_ledger


def test_inventory_identity_and_order():
    rows = coverage_ledger()['rows']
    assert len(rows) == 426
    assert len({r['rule'] for r in rows}) == len(rows)
    assert [r['formal_line'] for r in rows] == sorted(r['formal_line'] for r in rows)
    assert {r['section'] for r in rows} == {f'18.6.{i}' for i in range(1, 22)}
    assert rows[0]['formal_line'] == 11
    assert rows[-1]['formal_line'] == 2684


def test_inventory_does_not_claim_implementation():
    ledger = coverage_ledger()
    assert ledger['summary'] == {'total': 426, 'pending': 426, 'verified': 0}
    assert not ledger['grammar_conformance_verified']
    assert all(r['status'] == 'pending' and not r['production_conformance_verified'] for r in ledger['rows'])
    ledger['rows'][0]['status'] = 'verified'
    assert coverage_ledger()['rows'][0]['status'] == 'pending'
