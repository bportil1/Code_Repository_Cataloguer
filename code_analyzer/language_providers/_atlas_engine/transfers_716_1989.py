"""Partial source-local transfer and dependency evidence (§§6.7, 10.4–6, 15.5).

No expression evaluation, step-number resolution, argument binding or execution.
Validation artifacts carry spans and IDs, not copied label text.
"""
from collections import defaultdict
from dataclasses import asdict
from bisect import bisect_left

from .control_716_1989 import _items, _word, _punct, _group
from .symbols_716_1989 import _key
from .ast import TokenNode
from .tokens import TokenKind


def inspect_transfers(parsed, control, symbols, diagnostics):
    contexts = {r['statement_id']: r for r in control['statements']}
    blocks = {b['id']: b for b in control['blocks']}
    procedures = {b['open_statement_id']: b for b in blocks.values() if b['kind']=='procedure'}
    statements = {f'stmt-{i:06d}': s for i,s in enumerate(parsed.statements,1)}
    by_scope = defaultdict(list)
    # Index all same-scope identities, including nonprocedures and duplicates.
    # Never silently bind a call to a later declaration or another unit.
    for sym in symbols['symbols']:
        if sym['status'] not in ('declaration_candidate','duplicate_in_scope'):
            continue
        by_scope[sym['scope_id']].append(sym)
    definitions = defaultdict(list)
    source = parsed.to_source()
    for scope, syms in by_scope.items():
        for sym in syms:
            span = sym['label_span']; a,b = span['start']['offset'],span['end']['offset']
            label = source[a:b]
            key = label[1:-1].replace(' ','')[:16]
            definitions[(scope,key)].append(sym)
    # A sweep of diagnostics against ordered source spans, not quadratic matching.
    ends = [s.span.end.offset for s in statements.values()]
    ordered = list(statements.items()); bad = set()
    for d in diagnostics:
        a,b = d.span.start.offset,d.span.end.offset
        j = bisect_left(ends,a+1)
        while j<len(ordered) and ordered[j][1].span.start.offset<max(a+1,b):
            bad.add(ordered[j][0]); j+=1
    # Resolve containing procedure once per block, in source order.
    owners = {}
    for block in blocks.values():
        owners[block['id']] = block['id'] if block['kind']=='procedure' else owners.get(block['parent_block_id'])
    transfers, dependencies = [], []
    sym_by_id = {s['id']:s for s in symbols['symbols']}

    def dependency(sid, target, kind, status, section, span):
        dependencies.append({'id':f'ieee-dependency-{len(dependencies)+1:06d}',
            'source_statement_id':sid,'target_statement_id':target['statement_id'],
            'target_symbol_id':target['id'],'kind':kind,'status':status,'section':section,'span':span})

    for sid, stmt in statements.items():
        items = _items(stmt)
        if not items: continue
        ctx = contexts.get(sid,{})
        proc = owners.get(ctx.get('parent_block_id'))
        if _word(items[0],'PERFORM'):
            section='10.5'; key = _key(items[2]) if len(items)>2 else None
            valid = len(items)>=3 and _punct(items[1]) and key is not None
            pos=3
            if pos<len(items) and _group(items[pos]): pos+=1
            if pos<len(items) and _word(items[pos],'RESULT'):
                valid = valid and pos+1<len(items) and _group(items[pos+1]); pos+=2
            valid = valid and pos==len(items) and stmt.terminator is not None and sid not in bad
            r={'statement_id':sid,'kind':'perform','section':section,'span':asdict(stmt.span),
               'target_symbol_ids':[],'status':'invalid_transfer_envelope' if not valid else 'unresolved_procedure'}
            transfers.append(r)
            if not valid: continue
            unit_scope='scope-'+ctx['unit_open_statement_id'] if ctx.get('unit_open_statement_id') else 'scope-fragment'
            # Procedure-local data declarations can shadow a unit name; retain
            # that uncertainty rather than binding through an incompatible name.
            local=definitions.get(('scope-'+proc,key),[]) if proc else []
            matches=local or definitions.get((unit_scope,key),[])
            if not matches: continue
            r['target_symbol_ids']=[s['id'] for s in matches]
            if len(matches)!=1: r['status']='ambiguous_identity'; continue
            target=matches[0]; block=procedures.get(target['statement_id'])
            if target['kind']!='procedure': r['status']='nonprocedure_identity'; continue
            if statements[target['statement_id']].span.start.offset>=stmt.span.start.offset:
                r['status']='not_previously_defined'; continue
            if block is None or block['status']!='paired_envelopes_body_pending' or target['statement_id'] in bad:
                r['status']='invalid_definition_candidate'; continue
            if block['id']==proc:
                r['status']='recursive_call_not_supported'; continue
            r['status']='external_definition_candidate' if block['external'] else 'local_procedure_candidate_parameters_pending'
            dependency(sid,target,'procedure_call_candidate',r['status'],section,asdict(stmt.span))
        elif len(items)>=2 and _word(items[0],'GO') and _word(items[1],'TO'):
            valid=(len(items)==5 and _punct(items[2]) and _word(items[3],'STEP') and
                   isinstance(items[4],TokenNode) and items[4].token.kind==TokenKind.NUMBER and
                   items[4].token.lexeme.isascii() and items[4].token.lexeme.isdigit() and
                   len(items[4].token.lexeme) in (2,6) and stmt.terminator is not None and sid not in bad)
            transfers.append({'statement_id':sid,'kind':'go_to','section':'10.4','span':asdict(stmt.span),
                'status':'step_and_branch_flag_resolution_pending' if valid else 'invalid_transfer_envelope'})
        elif _word(items[0],'FINISH'):
            transfers.append({'statement_id':sid,'kind':'finish','section':'10.6','span':asdict(stmt.span),
                'status':'finish_envelope_recognized' if len(items)==1 and stmt.terminator is not None and sid not in bad else 'invalid_transfer_envelope'})
        elif ctx.get('role')=='leave':
            transfers.append({'statement_id':sid,'kind':'leave','section':ctx['section'],'span':asdict(stmt.span),
                'status':ctx['status'],'target_block_id':ctx.get('enclosing_candidate_block_id')})
    for ref in symbols['references']:
        if ref['status']=='visible_type_candidate' and ref['statement_id'] not in bad:
            target=sym_by_id[ref['target_symbol_ids'][0]]
            if target['statement_id'] not in bad:
                dependency(ref['statement_id'],target,'named_type_candidate','type_validation_pending','6.3, 15.5',ref['span'])
    for link in symbols['external_links']:
        if link['status']=='identity_candidate_type_check_pending':
            origin=sym_by_id[link['external_symbol_id']]; target=sym_by_id[link['global_candidate_ids'][0]]
            if origin['statement_id'] not in bad and target['statement_id'] not in bad:
                dependency(origin['statement_id'],target,'external_global_candidate','type_and_binding_validation_pending','6.3, 6.7',origin['label_span'])
    return {'schema':'code-analyzer.atlas.ieee716-1989.transfer-evidence@1',
            'status':'partial_source_local_candidates_not_execution_or_binding',
            'transfers':transfers,'dependencies':dependencies}
