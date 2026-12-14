"""Statement-level, intraprocedural Python control flow from native AST records.

The model describes possible normal transfers and explicit exceptions, not
runtime traces. It deliberately stops at unsupported cleanup/suspension
boundaries. Expressions, implicit exceptions and interprocedural effects are
not modeled. A disconnected source statement is retained, not claimed reachable.
"""
from collections import defaultdict
from .contracts import CONTROL_FLOW_SCHEMA, SYNTAX_TREE_SCHEMA

MODEL_VERSION = 1
REGION_KINDS = frozenset({'Module', 'FunctionDef', 'AsyncFunctionDef', 'ClassDef'})
SIMPLE = frozenset({'Assign', 'AnnAssign', 'AugAssign', 'Expr', 'Pass', 'Delete',
                    'Import', 'ImportFrom', 'Global', 'Nonlocal', 'TypeAlias',
                    'FunctionDef', 'AsyncFunctionDef', 'ClassDef'})
LIMITATIONS = [
    'Statement-level model: expression evaluation, short-circuiting, comprehensions and lambda bodies are not expanded.',
    'Implicit exceptions from expressions, calls, iteration, imports and other operations are not modeled.',
    'Regions are independent: no call/return linking, class-body invocation, generator or coroutine execution semantics.',
    'Branch feasibility and reachability are not established; assertions are modeled with assertions enabled.',
    'Exception type matching is a candidate model; exception type evaluation and implicit exceptions are not modeled.',
    'Native AST parsing alone does not certify compile-time scope or runtime validity.',
]


def build_python_control_flow(tree, *, source_revision):
    """Build from the exact canonical syntax tree (no source execution/reparse).

    Suites use explicit continuation destinations and a work stack. Loop else
    executes on normal exhaustion, while break bypasses it. Exception targets
    are scoped separately from loop targets. Unsupported constructs terminate
    at an unresolved boundary rather than assuming cleanup or fallthrough.
    """
    if tree.get('schema') != SYNTAX_TREE_SCHEMA or tree.get('language') != 'python':
        raise ValueError('Python control flow requires a Python syntax tree')
    if not tree['summary']['syntax_parsed']:
        return None
    records = {n['id']: n for n in tree['nodes']}
    children = defaultdict(list)
    for n in tree['nodes']:
        children[n['parent_id'], n['field']].append(n['id'])

    def suite(anchor, field):
        return children[anchor, field]

    # Detect suspension within a statement's expression fields without
    # attributing nested statements or deferred lambda bodies to the parent.
    suspension = {}
    for n in reversed(tree['nodes']):
        key = n['id']
        suspended = n['kind'] in ('Await', 'Yield', 'YieldFrom')
        if n['kind'] != 'Lambda':
            for field in n.get('fields', {}):
                if any(suspension[c] for c in suite(key, field)
                       if records[c].get('syntax_role') != 'statement' and records[c]['kind'] != 'ExceptHandler'):
                    suspended = True
        suspension[key] = suspended

    nodes, edges, regions, limitations = {}, [], [], list(LIMITATIONS)
    omitted = set()

    def statement_id(anchor):
        return 'pyflow:stmt:' + anchor

    def node(identifier, kind, name, region, anchor=None):
        if identifier in nodes:
            raise ValueError('Duplicate Python flow node')
        nodes[identifier] = {'id': identifier, 'kind': kind, 'name': name,
                             'region_id': region, 'syntax_id': anchor}
        return identifier

    def edge(start, end, kind, evidence, anchor=None, *, certainty='static'):
        # The anchors refer to original syntax occurrences, not inferred spans.
        edges.append({'id': f'pyflow:edge:{len(edges)+1}', 'source': start, 'target': end,
                      'kind': kind, 'certainty': certainty, 'evidence': evidence,
                      'syntax_ids': [anchor] if anchor is not None else []})

    def unresolved(start, anchor, region, reason):
        omitted.add(reason)
        target = node('pyflow:unknown:' + anchor, 'unresolved', reason, region, anchor)
        edge(start, target, 'unresolved', reason, anchor, certainty='unresolved')

    def first(body, continuation):
        return statement_id(body[0]) if body else continuation[0]

    for owner in tree['nodes']:
        if owner['kind'] not in REGION_KINDS:
            continue
        anchor = owner['id']; rid = 'pyflow:region:' + anchor
        entry = node(rid + ':entry', 'entry', 'Entry', rid)
        exit_id = node(rid + ':exit', 'exit', 'Exit', rid)
        region_name = owner['kind'] + (': ' + owner['name'] if owner['kind'] != 'Module' else '')
        regions.append({'id': rid, 'name': region_name, 'syntax_id': anchor,
                        'entry_id': entry, 'exit_id': exit_id})
        end = (exit_id, 'exit', 'Normal completion of region')
        # Context is (break destination, continue destination, exception target).
        # Each task describes a suite and the transfer on its normal completion.
        body = suite(anchor, 'body')
        edge(entry, first(body, end), 'entry', 'Enter region body', anchor)
        pending = [(body, end, (None, None, exit_id))]
        while pending:
            statements, continuation, context = pending.pop()
            break_to, continue_to, raise_to = context
            for i, sid in enumerate(statements):
                record = records[sid]; kind = record['kind']; current = statement_id(sid)
                next_transfer = ((statement_id(statements[i+1]), 'fallthrough', 'Next statement in same suite after normal completion')
                                 if i+1 < len(statements) else continuation)
                target, transfer, evidence = next_transfer
                node_kind = ('condition' if kind in ('If', 'Assert') else
                             'loop_header' if kind in ('While', 'For') else 'statement')
                label = kind + (': ' + record['name'] if record['name'] != kind else '')
                node(current, node_kind, label, rid, sid)
                if suspension[sid]:
                    unresolved(current, sid, rid, 'Suspension or resume semantics are not modeled (' + kind + ')')
                elif kind in SIMPLE:
                    edge(current, target, transfer, evidence, sid)
                elif kind == 'If':
                    yes, no = suite(sid, 'body'), suite(sid, 'orelse')
                    edge(current, first(yes, next_transfer), 'true', 'If test is true', sid)
                    edge(current, first(no, next_transfer), 'false', 'If test is false', sid)
                    pending.extend([(no, next_transfer, context), (yes, next_transfer, context)])
                elif kind in ('For', 'While'):
                    loop, otherwise = suite(sid, 'body'), suite(sid, 'orelse')
                    back = (current, 'loop_back', 'Normal loop body completion returns to loop header')
                    edge(current, first(loop, back), 'true',
                         'Next iteration available' if kind == 'For' else 'While test is true', sid)
                    edge(current, first(otherwise, next_transfer), 'false',
                         'Iterator exhausted normally' if kind == 'For' else 'While test is false', sid)
                    # A loop else suite is outside that loop's break/continue
                    # context (but may still be inside an enclosing loop).
                    pending.extend([(otherwise, next_transfer, context), (loop, back, (target, current, raise_to))])
                elif kind == 'Break':
                    if break_to is None:
                        unresolved(current, sid, rid, 'Break outside a modeled loop')
                    else:
                        edge(current, break_to, 'break', 'Break exits innermost loop, bypassing its else suite', sid)
                elif kind == 'Continue':
                    if continue_to is None:
                        unresolved(current, sid, rid, 'Continue outside a modeled loop')
                    else:
                        edge(current, continue_to, 'continue', 'Continue returns to innermost loop header', sid)
                elif kind == 'Return':
                    if owner['kind'] not in ('FunctionDef', 'AsyncFunctionDef'):
                        unresolved(current, sid, rid, 'Return outside a function region')
                    else:
                        edge(current, exit_id, 'return', 'Explicit return exits this function region', sid)
                elif kind == 'Raise':
                    edge(current, raise_to, 'raise', 'Explicit raise transfers to nearest modeled exception boundary', sid)
                elif kind == 'Assert':
                    failure = node('pyflow:assert-failure:' + sid, 'synthetic', 'AssertionError', rid, sid)
                    edge(current, target, 'true', 'Assertion succeeds (assertions enabled)', sid)
                    edge(current, failure, 'false', 'Assertion fails (assertions enabled)', sid)
                    edge(failure, raise_to, 'raise', 'Explicit assertion failure', sid)
                elif kind == 'Try' and not suite(sid, 'finalbody'):
                    handlers = suite(sid, 'handlers')
                    normal = suite(sid, 'orelse')
                    dispatch = node('pyflow:dispatch:' + sid, 'dispatch', 'Exception dispatch', rid, sid)
                    body = suite(sid, 'body')
                    on_success = ((first(normal, next_transfer), 'fallthrough', 'Try suite completed without modeled exception')
                                  if normal else next_transfer)
                    edge(current, first(body, on_success), 'fallthrough', 'Enter protected try suite', sid)
                    pending.extend([(normal, next_transfer, context),
                                    (body, on_success, (break_to, continue_to, dispatch))])
                    bare = False
                    for handler in handlers:
                        handler_node = node('pyflow:handler:' + handler, 'handler', 'Except handler', rid, handler)
                        handler_body = suite(handler, 'body')
                        if suspension[handler]:
                            unresolved(handler_node, handler, rid, 'Suspension in exception handler type is not modeled')
                        else:
                            edge(handler_node, first(handler_body, next_transfer), 'fallthrough', 'Enter selected handler body', handler)
                            pending.append((handler_body, next_transfer, context))
                        # Dynamic exception type tests are not evaluated. Later
                        # alternatives are possible only if preceding ones miss.
                        edge(dispatch, handler_node, 'exception', 'Handler candidate if earlier handlers do not match', handler, certainty='candidate')
                        if not suite(handler, 'type'):
                            bare = True
                            break
                    if not bare:
                        edge(dispatch, raise_to, 'exception', 'No handler matches; propagate to enclosing exception boundary', sid, certainty='candidate')
                else:
                    unresolved(current, sid, rid, 'Unsupported statement control semantics: ' + kind)

    # Order records for the recorded layout: entry, lexical evidence, exit.
    # Independent regions remain separate. No order implies execution.
    region_order = {r['id']: i for i, r in enumerate(regions)}
    def order(n):
        phase = 0 if n['kind'] == 'entry' else 2 if n['kind'] == 'exit' else 1
        original = records.get(n['syntax_id'])
        offset = original['span']['start']['offset'] if original else -1
        return region_order[n['region_id']], phase, offset

    return {'schema': CONTROL_FLOW_SCHEMA, 'source_revision': source_revision,
            'analysis_kind': 'static', 'coverage': 'partial',
            'limitations': limitations + sorted(omitted),
            'configuration': {'producer': 'python.ast.statement-control-flow', 'model_version': MODEL_VERSION,
                              'explicit_exceptions_only': True, 'assertions_enabled': True,
                              'interprocedural': False},
            'regions': regions, 'nodes': sorted(nodes.values(), key=order), 'edges': edges}
