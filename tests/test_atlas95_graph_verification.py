"""Graph integrity checks for the partial 1995 projections."""
from copy import deepcopy
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.graph_verification_716_1995 import verify_graphs


def audit(detail):
    return verify_graphs(detail['standard_typed_ast'], detail['standard_control_flow'],
        detail['standard_data_flow'], detail['standard_signal_dependencies'],
        detail['standard_timing_event_graph'], detail['standard_call_graph'],
        detail['standard_resource_graph'], detail['standard_databus_graph'])


class GraphVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
                  " 100002 DEFINE, 'PROC', PROCEDURE $\n"
                  " 100003 FINISH $\n"
                  " 100004 END, 'PROC' $\n"
                  " 100005 PERFORM, 'PROC' $\n"
                  " 100006 CALCULATE, 'A' = 1 $\n"
                  " 100007 CALCULATE, 'B' = 'A' + 2 $\n"
                  " 100008 ENABLE, OUTPUT TO NEW 'PATH', VIA 'F' $\n"
                  " 100009 OUTPUT, TO 'F', 1 $\n"
                  " 100010 ENABLE, EXCHANGE-CONFIGURATION 'C', A $\n"
                  " 100011 DO, EXCHANGE USING 'C', B $\n"
                  " 100012 FINISH $\n"
                  " 100013 TERMINATE, ATLAS PROGRAM 'P' $")
        cfg = analysis_config_from_dialect({'profile':'ieee-716-1995'})
        parsed = parse_tokens(lex_source(source, config=cfg.lexer), config=cfg.parser)
        cls.detail, errors = require_standard_profile('ieee-716-1995').backend.details(parsed, 'ieee-716-1995')
        if errors:
            raise AssertionError(errors)

    def test_nonempty_graphs_are_consistent(self):
        report = self.detail['standard_graph_verification']
        self.assertEqual(report, audit(self.detail))
        self.assertEqual(report['issue_counts'], {})
        for name in ('control','data','calls','resources','databus'):
            self.assertGreater(report['graphs'][name]['edges'], 0, name)
        self.assertFalse(report['execution_semantics_verified'])

    def test_broken_endpoints_and_evidence(self):
        d = deepcopy(self.detail)
        d['standard_control_flow']['graphs'][0]['edges'][0]['target'] = 'missing'
        next(g for g in d['standard_data_flow']['graphs'] if g['def_use_edges'])['def_use_edges'][0]['name'] = 'wrong'
        d['standard_call_graph']['edges'][0]['call_node_id'] = 'missing'
        d['standard_resource_graph']['edges'][0]['target'] = 'missing'
        d['standard_databus_graph']['edges'][0]['reference_node_id'] = 'missing'
        report = audit(d)
        self.assertEqual(report['status'], 'graph_integrity_issues')
        found = {(i['graph'],i['code']) for i in report['issues']}
        for pair in (('control','missing_edge_endpoint'), ('data','definition_name_mismatch'),
                     ('calls','missing_evidence_anchor'), ('calls','candidate_edge_mismatch'),
                     ('resources','missing_edge_endpoint'), ('databus','missing_evidence_anchor')):
            self.assertIn(pair, found)

    def test_signal_and_timing_candidate_mismatch(self):
        d = deepcopy(self.detail)
        d['standard_signal_dependencies']['edges'].append({'source':'absent','target':'absent'})
        d['standard_timing_event_graph']['edges'].append(
            {'source':'absent','target':'absent','reference_node_id':'absent'})
        found = {(i['graph'],i['code']) for i in audit(d)['issues']}
        self.assertIn(('signals','candidate_edge_mismatch'), found)
        self.assertIn(('timing','missing_evidence_anchor'), found)


if __name__ == '__main__':
    unittest.main()
