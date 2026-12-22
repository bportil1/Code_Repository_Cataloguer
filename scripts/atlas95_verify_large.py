"""Verify an original synthetic IEEE 716-1995 program locally.

This checks selected structural invariants, not standard conformance.
"""
import argparse
from collections import Counter
import hashlib
import json
from time import perf_counter
import tracemalloc

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile

COMMENT = 'C several words in one comment $'


def synthetic_program(statements):
    if type(statements) is not int or statements < 1:
        raise ValueError('statements must be a positive integer')
    return (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
            + (COMMENT + "\n 100002 CALCULATE, 'X' = 'X' + 1 $\n") * statements
            + " 100003 FINISH $\n 100004 TERMINATE, ATLAS PROGRAM 'P' $")


def verify_program(statements):
    source = synthetic_program(statements)
    cfg = analysis_config_from_dialect({'profile': 'ieee-716-1995'})
    backend = require_standard_profile('ieee-716-1995').backend
    start = perf_counter()
    parsed = parse_tokens(lex_source(source, config=cfg.lexer), config=cfg.parser)
    detail, errors = backend.details(parsed, 'ieee-716-1995')
    elapsed = perf_counter() - start
    checks = {}

    def check(name, actual, expected):
        checks[name] = {'passed': actual == expected}
        if actual != expected:
            checks[name].update(actual=actual, expected=expected)

    check('analysis_errors', list(errors), [])
    check('cst_roundtrip', cst_to_source(detail['standard_concrete_syntax']) == source, True)
    kinds = Counter(n['kind'] for n in detail['standard_typed_ast']['nodes'])
    check('calculate_nodes', kinds['calculate_statement'], statements)
    check('assignment_nodes', kinds['assignment'], statements)
    comments = detail['standard_comment_records']['records']
    check('comment_count', len(comments), statements)
    check('comment_text_and_spans', all(
        c['text'] == COMMENT and c['terminated']
        and source[c['span']['start']['offset']:c['span']['end']['offset']] == COMMENT
        for c in comments), True)
    for key in ('ast', 'semantic', 'graph'):
        report = detail['standard_' + key + '_verification']
        check(key + '_issues', report['issue_counts'], {})
    graphs = detail['standard_graph_verification']['graphs']
    check('control_edges', graphs['control']['edges'], statements + 2)
    check('data_edges', graphs['data']['edges'], statements - 1)
    return {'schema': 'code-analyzer.atlas.ieee716-1995.large-verification@1',
            'status': 'passed' if all(c['passed'] for c in checks.values()) else 'failed',
            'statements': statements, 'source_characters': len(source),
            'source_sha256': hashlib.sha256(source.encode('utf-8')).hexdigest(),
            'ast_nodes': sum(kinds.values()), 'analysis_seconds': elapsed,
            'checks': checks, 'grammar_conformance_verified': False,
            'execution_semantics_verified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--statements', type=int, default=1000)
    parser.add_argument('--memory', action='store_true', help='Measure Python allocations with tracemalloc')
    args = parser.parse_args()
    if args.statements < 1:
        parser.error('statements must be positive')
    if args.memory:
        tracemalloc.start()
    try:
        report = verify_program(args.statements)
        if args.memory:
            _, peak = tracemalloc.get_traced_memory()
            report['peak_traced_bytes'] = peak
    finally:
        if args.memory:
            tracemalloc.stop()
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
