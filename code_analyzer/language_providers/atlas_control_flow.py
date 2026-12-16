"""Opt-in intraregion ATLAS control-flow candidates from existing parser evidence.

No default dialect, hardware semantics, inter-file transfer or execution claim.
Unknown constructs stop at unresolved boundaries; later records are retained
without a claim of reachability. Block suites are processed iteratively.
"""
from bisect import bisect_right
from collections import defaultdict

from .contracts import CONTROL_FLOW_SCHEMA

LIMITATIONS = [
    'Explicit lexical conventions only; no verified ATLAS grammar or execution semantics.',
    'Conditions and loop feasibility are not evaluated; loop model assumes a pre-test condition.',
    'Only configured statement heads and paired structural blocks are modeled; unknown constructs stop at unresolved boundaries.',
    'Independent region declarations are assumed to skip their bodies in the enclosing region; no call, exception, cleanup or inter-file transfer semantics.',
    'Jump candidates require explicit typed label evidence in the same structural suite, scope and region; no inferred or indirect targets.',
    'Disconnected nodes are retained without a reachability claim; unsupported block bodies remain in the AST.',
]


def build_atlas_control_flow(artifact, config, *, source_revision):
    if config is None:
        return None
    tree = artifact['structural_ast']
    syntax = {n['id']: n for n in tree['nodes']}
    statements = {s['id']: s for s in artifact['statements']}
    children = defaultdict(list)
    bad = set()
    for n in tree['nodes']:
        if n['kind'] in ('block_candidate', 'statement'):
            if n['kind'] == 'block_candidate' or n.get('boundary_role') not in ('opener', 'closer'):
                children[n['parent_id']].append(n['id'])
        elif n['kind'] == 'punctuation_group' and n['status'] != 'paired':
            bad.add(n['statement_id'])
    # Associate lexical/parser/hierarchy diagnostics with affected statements.
    ordered = list(statements.values())
    ends = [s['span']['end']['offset'] for s in ordered]
    for d in artifact['diagnostics']:
        if d.get('phase') == 'symbol_index':
            continue
        a, b = d['span']['start']['offset'], d['span']['end']['offset']
        i = bisect_right(ends, a)
        while i < len(ordered) and ordered[i]['span']['start']['offset'] < max(a+1, b):
            bad.add(ordered[i]['id']); i += 1
    for s in ordered:
        if not s['terminated'] or syntax[s['id']].get('boundary_role') == 'unpaired_closer':
            bad.add(s['id'])

    def tokens(sid):
        # TokenNode.to_dict uses the token's kind (identifier, whitespace, etc.).
        items = [e for e in statements[sid]['elements'] if e['kind'] not in ('whitespace', 'newline', 'comment', 'flag')]
        if statements[sid]['numeric_prefix_candidate'] is not None and items and items[0]['kind'] == 'number':
            items = items[1:]
        return items

    heads = sorted(config.statements, key=lambda x: (-len(x[0].split()), x[0]))
    block_roles = dict(config.blocks)
    def matches(items, head):
        words = head.split()
        return len(items) >= len(words) and all(t['kind'] == 'identifier' and t['lexeme'].upper() == w for t,w in zip(items, words))

    def is_else(sid):
        return sid in statements and matches(tokens(sid), config.else_head)

    def exact_else(sid):
        if sid not in statements:
            return False
        items = tokens(sid)
        return matches(items, config.else_head) and len(items) == len(config.else_head.split())

    symbols = {s['symbol_id']: s for s in artifact['symbols'] if s['kind'] == 'label'}
    labels_by_statement = defaultdict(list)
    for symbol in symbols.values():
        labels_by_statement[symbol['statement_id']].append(symbol)

    def name_operand(items, head):
        tail = items[len(head.split()):]
        if tail and tail[0].get('lexeme') == ',':
            tail = tail[1:]
        return tail[0] if len(tail) == 1 and tail[0]['kind'] in ('identifier', 'number') else None

    def valid_label(symbol, items, head):
        operand = name_operand(items, head)
        return (operand is not None and not symbol['has_source_diagnostics']
                and ' '.join(symbol['declaration_head'].upper().split()) == head
                and symbol['declaration_head_span']['start'] == items[0]['span']['start']
                and symbol['span'] == operand['span'])

    nodes, edges, regions, deferred = {}, [], [], []
    reasons = set()
    suites = {}
    suite_number = 0
    def sid_node(sid):
        return 'atlasflow:stmt:' + sid

    def unit_id(unit):
        return sid_node(syntax[unit].get('opener_statement_id', unit))

    def node(nid, kind, name, rid, anchor=None):
        if nid in nodes:
            raise ValueError('Duplicate ATLAS flow node')
        nodes[nid] = {'id': nid, 'kind': kind, 'name': name, 'region_id': rid, 'syntax_id': anchor}
        return nid

    def edge(start, target, kind, evidence, *anchors):
        edges.append({'id': f'atlasflow:edge:{len(edges)+1}', 'source': start, 'target': target,
                      'kind': kind, 'certainty': 'unresolved' if kind == 'unresolved' else 'candidate',
                      'evidence': evidence, 'syntax_ids': list(dict.fromkeys(a for a in anchors if a is not None))})

    def unresolved(start, anchor, rid, reason):
        reasons.add(reason)
        target = node('atlasflow:unknown:' + anchor, 'unresolved', reason, rid, anchor)
        edge(start, target, 'unresolved', reason, anchor)

    def first(body, continuation):
        return unit_id(body[0]) if body else continuation

    tasks = []
    def region(anchor, body, name, closer=None):
        rid = 'atlasflow:region:' + (anchor or 'file')
        entry = node(rid + ':entry', 'entry', 'Entry', rid, anchor)
        exit_id = node(rid + ':exit', 'exit', 'Exit', rid, closer)
        regions.append({'id': rid, 'name': name, 'syntax_id': anchor, 'entry_id': entry, 'exit_id': exit_id})
        edge(entry, first(body, exit_id), 'entry', 'Configured candidate region entry', anchor)
        tasks.append((body, exit_id, rid, exit_id, None, None))

    region(None, children[None], 'ATLAS file')
    while tasks:
        body, continuation, rid, exit_id, loop_head, loop_exit = tasks.pop()
        suite_number += 1
        for i, unit in enumerate(body):
            n = syntax[unit]; anchor = n.get('opener_statement_id', unit)
            suites[anchor] = suite_number
            start = unit_id(unit); following = unit_id(body[i+1]) if i+1 < len(body) else continuation
            if n['kind'] == 'block_candidate':
                role = block_roles.get(n['rule']['opener']); closer = n['closer_statement_id']
                inner = children[unit]
                else_positions = [j for j, item in enumerate(inner) if is_else(item)]
                # Reject malformed or unexpected branch delimiters rather than guessing nesting.
                valid = (role is not None and n['status'] == 'paired' and anchor not in bad and closer not in bad
                         and (not else_positions or role == 'condition' and len(else_positions) == 1 and inner[else_positions[0]] not in bad
                              and exact_else(inner[else_positions[0]])))
                node(start, {'condition': 'condition', 'loop': 'loop_header'}.get(role, 'statement') if valid else 'statement', n['name'], rid, anchor)
                if not valid:
                    unresolved(start, anchor, rid, 'Unconfigured, incomplete or malformed block candidate')
                    continue
                if role == 'region':
                    edge(start, following, 'fallthrough', 'Configured region declaration skips its body', anchor)
                    region(anchor, inner, f"{n['name']} ({anchor})", closer)
                    continue
                close = node(sid_node(closer), 'statement', syntax[closer]['name'], rid, closer)
                if role == 'loop':
                    edge(start, first(inner, close), 'true', 'Configured pre-test loop body', anchor)
                    edge(start, following, 'false', 'Configured loop exit', anchor, closer)
                    edge(close, start, 'loop_back', 'Configured loop closer repeats condition', closer, anchor)
                    tasks.append((inner, close, rid, exit_id, start, following))
                else:
                    edge(close, following, 'fallthrough', 'Configured block completion', closer)
                    if role == 'sequence':
                        edge(start, first(inner, close), 'fallthrough', 'Configured sequential block', anchor)
                        tasks.append((inner, close, rid, exit_id, loop_head, loop_exit))
                    else:
                        if else_positions:
                            j = else_positions[0]; marker = inner[j]; left, right = inner[:j], inner[j+1:]
                            marker_node = node(sid_node(marker), 'statement', config.else_head, rid, marker)
                            edge(start, marker_node, 'false', 'Configured alternative branch', anchor, marker)
                            edge(marker_node, first(right, close), 'fallthrough', 'Configured alternative suite entry', marker)
                            tasks.append((right, close, rid, exit_id, loop_head, loop_exit))
                        else:
                            left = inner
                            edge(start, close, 'false', 'Configured condition without alternative', anchor, closer)
                        edge(start, first(left, close), 'true', 'Configured condition body', anchor)
                        tasks.append((left, close, rid, exit_id, loop_head, loop_exit))
                continue
            items = tokens(anchor)
            matched = next(((h,r) for h,r in heads if matches(items,h)), (None,None))
            head, role = matched
            if anchor in bad or is_else(anchor):
                role = None
            # Bare break/continue have no supported operands.
            if role in ('break', 'continue') and len(items) != len(head.split()):
                role = None
            if role == 'label' and not any(valid_label(symbol, items, head) for symbol in labels_by_statement[anchor]):
                role = None
            node(start, 'statement', n['name'], rid, anchor)
            if role in ('fallthrough', 'label'):
                edge(start, following, 'fallthrough', 'Configured statement continuation: ' + head, anchor)
            elif role == 'return' and rid != 'atlasflow:region:file':
                edge(start, exit_id, 'return', 'Configured independent region return', anchor)
            elif role == 'break' and loop_exit is not None:
                edge(start, loop_exit, 'break', 'Configured nearest loop exit', anchor)
            elif role == 'continue' and loop_head is not None:
                edge(start, loop_head, 'continue', 'Configured nearest loop continuation', anchor)
            elif role == 'jump':
                deferred.append((start, anchor, rid, head, items))
            else:
                unresolved(start, anchor, rid, 'Unsupported statement or transfer outside configured context')

    references = defaultdict(list)
    for ref in artifact['references']:
        if ref['kind_hint'] == 'label' and ref['recognition'] == 'opt_in_reference_introducer':
            references[ref['statement_id']].append(ref)
    for start, anchor, rid, head, items in deferred:
        operand = name_operand(items, head)
        refs = [r for r in references[anchor] if ' '.join(r['introducer'].upper().split()) == head
                and r['introducer_span']['start'] == items[0]['span']['start']
                and operand is not None and r['span'] == operand['span']]
        found = False; incomplete = len(refs) != 1
        for ref in refs:
            if not ref['target_symbol_ids']:
                incomplete = True
            for target_id in ref['target_symbol_ids']:
                symbol = symbols.get(target_id)
                target_anchor = symbol['statement_id'] if symbol else None
                target = nodes.get(sid_node(target_anchor)) if target_anchor else None
                target_items = tokens(target_anchor) if target else []
                label_head, label_role = next(((h,r) for h,r in heads if matches(target_items,h)), (None,None))
                if (not target or target['region_id'] != rid or symbol['scope_id'] != ref['scope_id']
                        or suites.get(target_anchor) != suites[anchor]
                        or target_anchor in bad or label_role != 'label'
                        or not valid_label(symbol, target_items, label_head)
                        or syntax[target_anchor].get('boundary_role') is not None):
                    incomplete = True; continue
                edge(start, target['id'], 'jump', 'Explicit typed label candidate: ' + ref['reference_id'] + ' → ' + target_id, anchor, target_anchor)
                found = True
        if incomplete or not found:
            unresolved(start, anchor, rid, 'Missing or unsupported local label transfer candidate')
    return {'schema': CONTROL_FLOW_SCHEMA, 'source_revision': source_revision,
            'analysis_kind': 'candidate', 'coverage': 'partial',
            'configuration': {'model_version': 1, **config.to_dict()},
            'limitations': LIMITATIONS + sorted(reasons), 'regions': regions,
            'nodes': list(nodes.values()), 'edges': edges}
