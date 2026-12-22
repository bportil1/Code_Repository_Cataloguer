"""Independent, original syntax fixtures for the partial IEEE 716-1995 profile."""
from collections import Counter
import json
from pathlib import Path
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source
from code_analyzer.language_providers._atlas_engine.hierarchy import build_hierarchy

ROOT = Path(__file__).parent / 'fixtures' / 'atlas95_suite'


class StandardFixtureSuite(unittest.TestCase):
    def test_authored_cases(self):
        manifest = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['schema'], 'code-analyzer.atlas95-fixtures@1')
        cases = manifest['cases']
        self.assertEqual(len(cases), len({c['id'] for c in cases}))
        cfg = analysis_config_from_dialect({'profile':'ieee-716-1995'})
        backend = require_standard_profile('ieee-716-1995').backend
        for case in cases:
            with self.subTest(case=case['id'], sections=case['sections']):
                self.assertTrue(case['sections'])
                source = (ROOT / case['file']).read_bytes().decode('utf-8')
                if case.get('line_endings') == 'crlf':
                    source = source.replace('\n', '\r\n')
                lexed = lex_source(source, config=cfg.lexer)
                self.assertEqual(''.join(t.lexeme for t in lexed.tokens), source)
                self.assertEqual([t.lexeme for t in lexed.tokens if t.kind.value == 'comment'], case['comments'])
                parsed = parse_tokens(lexed, config=cfg.parser)
                detail, errors = backend.details(parsed, 'ieee-716-1995')
                self.assertFalse(errors)
                self.assertEqual(cst_to_source(detail['standard_concrete_syntax']), source)
                ast = detail['standard_typed_ast']
                counts = Counter(n['kind'] for n in ast['nodes'])
                for kind, expected in case['node_counts'].items():
                    self.assertEqual(counts[kind], expected, kind)
                codes = {d['code'] for d in ast['structural_diagnostics']}
                codes.update(d.code for d in lexed.diagnostics)
                self.assertEqual(set(case['diagnostic_codes']), codes)
                graph = backend.project_syntax(build_hierarchy(parsed), detail).to_dict()
                ids = {n['id'] for n in graph['nodes']}
                self.assertEqual(len(ids), len(graph['nodes']))
                for node in graph['nodes']:
                    self.assertTrue(node['parent_id'] is None or node['parent_id'] in ids)
                    span = node['span']
                    self.assertTrue(0 <= span['start']['offset'] <= span['end']['offset'] <= len(source))
                self.assertFalse(ast['summary']['grammar_validated'])


if __name__ == '__main__':
    unittest.main()
