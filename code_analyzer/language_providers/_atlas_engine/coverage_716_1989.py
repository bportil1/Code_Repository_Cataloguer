"""Section-level implementation audit for IEEE 716-1989 (STD-10).

References identify requirements, not reproduced standard text. Test references
identify relevant authored regression tests, not a record that tests were run.
A section with partial evidence is not a validated grammar production.
"""
from __future__ import annotations

# id, sections, implemented evidence, outstanding requirements, test module
_ROWS = (
    ('conventions', '2.2–2.3', 'Explicit profile and precedence metadata', 'Production-by-production formal syntax audit; extension declarations', 'test_atlas_std01_profile'),
    ('program_module', '3.1; 4.1; 18.3.3; 18.4.4.1', 'Program/module boundary pairing and names', 'Complete program membership, mandatory procedural structure and non-ATLAS units', 'test_atlas_std03_grammar'),
    ('statement_layout', '3.2; 15.3; 18.5.4.3', 'Fixed fields, dollar termination and commentary recognition', 'Inherited step numbers, contextual flag association and complete layout rules', 'test_atlas_std02_lexer'),
    ('preamble', '6.1–6.2; 18.3.3', 'Unit and procedure scope records', 'Preamble ordering and all permitted statement kinds', 'test_atlas_std05_symbols'),
    ('declarations', '6.3; 15.5; 18.4.4.2', 'Declaration envelopes, scope and direct named-type candidates', 'Complete types, initializers, member access and type compatibility', 'test_atlas_std05_symbols'),
    ('define_signal', '6.4; 6.6', None, 'Signal definition grammar, substitution and reference validation', None),
    ('procedures', '6.7; 10.5; 18.3.3', 'Procedure envelopes, symbol identities and PERFORM candidates', 'Formal parameters, argument compatibility, procedure invocation and return semantics', 'test_atlas_std04_control; test_atlas_std08_flow'),
    ('resources_inclusion', '6.8–6.9', None, 'REQUIRE, INCLUDE, module membership and equipment resource declarations', None),
    ('identify_events', '6.10–6.16', None, 'IDENTIFY forms, timer/event definitions and binding', None),
    ('digital_definitions', '6.17–6.21', None, 'Digital configuration, extension, protocol, exchange and timing definitions', None),
    ('procedural_grammar', '7; 18.3–18.4', 'Partial procedural envelopes and source order', 'Complete statement productions and placement constraints', 'test_atlas_std04_control; test_atlas_std06_operations'),
    ('data_processing', '8', None, 'CALCULATE, COMPARE, expression and evaluation grammar', None),
    ('input_output', '9', None, 'INPUT, OUTPUT and file access grammar and semantics', None),
    ('control', '10.1–10.3; 18.4.4.5', 'IF/ELSE, WHILE, FOR and candidate transfers', 'Expression grammar, explicit LEAVE STEP and all segment constraints', 'test_atlas_std04_control; test_atlas_std08_flow'),
    ('transfers', '10.4–10.7', 'GO TO envelope, PERFORM candidates and FINISH recognition', 'Branch flag association, alternate entries, target and signature validation, digital configuration enabling', 'test_atlas_std08_flow'),
    ('signals', '11; 18.4.4.6', 'Selected signal and digital operation envelopes', 'Full noun/modifier, field, connection, measurement and equipment semantics', 'test_atlas_std06_operations'),
    ('timing', '12; 18.4.4.7', 'Timer envelopes and paired DO blocks', 'Timer/event binding, body restrictions and timing semantics', 'test_atlas_std06_operations'),
    ('macros', '13; 18.4.4.8', 'Selected exchange and update envelopes', 'Macro payload grammar, definitions and effects', 'test_atlas_std06_operations'),
    ('fields', '14', 'Top-level operation field spans', 'Field/subfield productions, expressions, quantities, units, ranges and connections', 'test_atlas_std06_operations'),
    ('lexical_components', '15; 18.5', 'Basic literal forms, character checks and label identity', 'Contextual character restrictions, special escapes, operators and full lexical productions', 'test_atlas_std02_lexer; test_atlas_std05_symbols'),
    ('nouns_modifiers', '16–17', None, 'Complete noun/modifier vocabulary and allowed combinations', None),
    ('formal_syntax', '18.2–18.5', 'Partial grammar-informed AST with lexical payloads', 'Complete production inventory, parser implementation and positive/negative conformance evidence', 'test_atlas_std07_syntax'),
    ('cross_file', '3.1; 6.3; 6.7; 6.9; 15.5', 'Reviewed-group explicit GLOBAL/EXTERNAL identity candidates', 'Complete INCLUDE linkage, visibility, type and signature compatibility', 'test_atlas_std09_group'),
)


def coverage_ledger() -> dict:
    rows = [dict(id=key, sections=sections, status='partial' if evidence else 'pending',
                 implementation_evidence=evidence, remaining_requirements=remaining,
                 authored_test_modules=tests.split('; ') if tests else [],
                 production_conformance_verified=False)
            for key, sections, evidence, remaining, tests in _ROWS]
    return {'schema': 'code-analyzer.atlas.ieee716-1989.coverage-ledger@1',
            'basis': 'section_level_implementation_audit_not_exhaustive_production_inventory',
            'reference': 'IEEE Std 716-1989', 'rows': rows,
            'summary': {'partial_rows': sum(r['status']=='partial' for r in rows),
                        'pending_rows': sum(r['status']=='pending' for r in rows),
                        'verified_production_rows': 0},
            'test_evidence': 'authored_regression_test_references_not_execution_results',
            'acceptance_basis': {'status': 'pending_standard_derived_coverage',
                'real_source_required': False,
                'required_evidence': ['Independently reviewed standard-derived positive and negative fixtures',
                    'Production-level expected parse and diagnostic results',
                    'Expected symbol, control-flow and cross-file relationships']},
            'grammar_conformance_verified': False}
