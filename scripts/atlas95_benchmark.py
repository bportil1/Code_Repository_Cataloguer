"""Benchmark local 1995 parsing on original synthetic source."""
import argparse
import hashlib
import json
from statistics import median
from time import perf_counter

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--statements', type=int, default=250)
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--stage', choices=('full', 'cst'), default='full')
    parser.add_argument('--digest', action='store_true', help='Hash output after timing')
    args = parser.parse_args()
    if args.statements < 1 or args.repeat < 1:
        parser.error('statements and repeat must be positive')
    source = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
              + " 100002 CALCULATE, 'X' = 'X' + 1 $\n" * args.statements
              + " 100003 FINISH $\n 100004 TERMINATE, ATLAS PROGRAM 'P' $")
    cfg = analysis_config_from_dialect({'profile':'ieee-716-1995'})
    backend = require_standard_profile('ieee-716-1995').backend
    from code_analyzer.language_providers._atlas_engine.cst_716_1995 import build_cst
    def parse():
        return parse_tokens(lex_source(source, config=cfg.lexer), config=cfg.parser)
    parsed = parse() if args.stage == 'cst' else None
    def run():
        if args.stage == 'cst':
            return build_cst(parsed)
        details, errors = backend.details(parse(), 'ieee-716-1995')
        if errors:
            raise RuntimeError(errors)
        return details
    # Warm imports and caches before measuring.
    warm = run()
    del warm
    times = []
    for _ in range(args.repeat):
        start = perf_counter()
        details = run()
        times.append(perf_counter() - start)
    report = {'stage':args.stage, 'statements':args.statements, 'seconds':times, 'median_seconds':median(times)}
    if args.digest:
        digest = hashlib.sha256()
        encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False)
        for chunk in encoder.iterencode(details):
            digest.update(chunk.encode('ascii'))
        report['output_sha256'] = digest.hexdigest()
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
