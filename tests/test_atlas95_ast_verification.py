"""Verify AST integrity independently of grammar and semantic validity."""
from copy import deepcopy
from pathlib import Path
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.ast_verification_716_1995 import verify_typed_ast
from code_analyzer.language_providers.python_syntax import SourcePositions


class ASTVerificationTests(unittest.TestCase):
    def test_authored_fixtures(self):
        root = Path(__file__).parent / 'fixtures' / 'atlas95_suite'
        cfg = analysis_config_from_dialect({'profile':'ieee-716-1995'})
        backend = require_standard_profile('ieee-716-1995').backend
        for file in sorted(root.glob('*.txt')):
            with self.subTest(file=file.name):
                source = file.read_bytes().decode('utf-8')
                parsed = parse_tokens(lex_source(source, config=cfg.lexer), config=cfg.parser)
                detail, errors = backend.details(parsed, 'ieee-716-1995')
                self.assertFalse(errors)
                report = detail['standard_ast_verification']
                self.assertEqual(report['issue_counts'], {})
                self.assertEqual(report, verify_typed_ast(detail['standard_typed_ast'], source))
                self.assertFalse(report['grammar_conformance_verified'])
                self.assertFalse(report['semantics_verified'])

    def test_corrupt_tree_reports_independent_issues(self):
        source = 'abc\r\ndef'
        span = SourcePositions(source).span
        ast = {'root_ids':['root'], 'nodes':[
            {'id':'root','parent_id':None,'span':span(0,len(source))},
            {'id':'a','parent_id':'b','span':span(0,2)},
            {'id':'b','parent_id':'a','span':span(2,3)},
            {'id':'orphan','parent_id':'absent','span':span(0,1)},
            {'id':'a','parent_id':'root','span':span(0,1)},
            {'id':'bad','parent_id':'root','span':span(0,1)}]}
        ast['nodes'][-1]['span']['end']['column'] = 99
        codes = verify_typed_ast(ast, source)['issue_counts']
        for code in ('parent_cycle','child_outside_parent','missing_parent','duplicate_id','position_mismatch'):
            self.assertIn(code, codes)

    def test_invalid_spans_and_parent_types(self):
        ast = {'root_ids':[], 'nodes':[
            {'id':'x','parent_id':[], 'span':{'start':{'offset':-1},'end':{'offset':5}}},
            {'id':'','parent_id':None}]}
        codes = verify_typed_ast(ast, 'abc')['issue_counts']
        for code in ('invalid_parent_id','invalid_span','invalid_id','root_count'):
            self.assertIn(code, codes)

    def test_deep_tree_without_recursion(self):
        span = SourcePositions('x').span(0,1)
        nodes = [{'id':str(i),'parent_id':str(i-1) if i else None,'span':deepcopy(span)}
                 for i in range(6000)]
        report = verify_typed_ast({'root_ids':['0'],'nodes':nodes}, 'x')
        self.assertEqual(report['status'], 'structurally_consistent')


if __name__ == '__main__':
    unittest.main()
