"""Checks evidence links and preserves the distinction from semantic validity."""
from copy import deepcopy
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.semantic_verification_716_1995 import verify_semantic_evidence


class SemanticVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
                  " 100002 DECLARE, VARIABLE, 'X' IS INTEGER $\n"
                  " 100003 CALCULATE, 'X' = 2 + 3 $\n"
                  " 100004 FINISH $\n"
                  " 100005 TERMINATE, ATLAS PROGRAM 'P' $")
        cfg = analysis_config_from_dialect({'profile':'ieee-716-1995'})
        parsed = parse_tokens(lex_source(source, config=cfg.lexer), config=cfg.parser)
        cls.detail, errors = require_standard_profile('ieee-716-1995').backend.details(parsed, 'ieee-716-1995')
        if errors:
            raise AssertionError(errors)

    def test_partial_evidence_is_consistent(self):
        report = self.detail['standard_semantic_verification']
        self.assertEqual(report['status'], 'evidence_consistent')
        self.assertEqual(report['observations']['reference_statuses'], {'lexical_candidate':1})
        self.assertEqual(report['observations']['typed_declarations'], 1)
        self.assertFalse(report['semantic_validation_verified'])

    def test_corrupted_links_and_status(self):
        d = deepcopy(self.detail)
        d['standard_symbol_table']['symbols'][0]['node_id'] = 'missing'
        d['standard_scope_analysis']['references'][0]['status'] = 'unresolved'
        d['standard_scope_analysis']['references'][0]['candidate_symbol_ids'].append('missing')
        d['standard_type_analysis']['declarations'][0]['symbol_id'] = 'missing'
        d['standard_expression_semantics']['expressions'][0]['node_id'] = 'missing'
        report = verify_semantic_evidence(d['standard_typed_ast'], d['standard_symbol_table'],
            d['standard_scope_analysis'], d['standard_type_analysis'], d['standard_expression_semantics'],
            d['standard_ast_verification'])
        self.assertEqual(report['status'], 'evidence_inconsistent')
        for code in ('symbol_node_missing','reference_status_mismatch','reference_symbol_missing',
                     'type_symbol_missing','expression_node_missing'):
            self.assertIn(code, report['issue_counts'])

    def test_scope_cycle_and_structure_failure(self):
        d = deepcopy(self.detail)
        scope = d['standard_symbol_table']['scopes'][0]
        scope['parent_scope'] = scope['id']
        report = verify_semantic_evidence(d['standard_typed_ast'], d['standard_symbol_table'],
            d['standard_scope_analysis'], d['standard_type_analysis'], d['standard_expression_semantics'],
            {'status':'structural_issues'})
        self.assertIn('scope_cycle', report['issue_counts'])
        self.assertIn('ast_structure_inconsistent', report['issue_counts'])


if __name__ == '__main__':
    unittest.main()
