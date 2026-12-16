"""IEEE profile's partial intra-region graph; no actual execution claims.

Uses the existing control-flow contract; unknown/malformed payloads and
unsupported transfers stop at explicit unresolved nodes. Calls and data
relationships remain separate dependency evidence, not inter-region transfers.
"""
from collections import defaultdict
from bisect import bisect_left
from .contracts import CONTROL_FLOW_SCHEMA

LIMITATIONS = [
    'IEEE 716-1989 partial grammar envelopes, not validated execution or reachability.',
    'IF/WHILE/FOR edges describe candidate branches; expression types and iteration feasibility are not checked.',
    'GO TO, explicit LEAVE STEP, calls/returns across regions and alternate entry points are unresolved.',
    'DO timing bodies, macro effects, unknown operations and invalid envelopes are not modeled as sequential execution.',
    'Only recognized operation envelopes have normal-completion candidates; equipment effects and exceptions are unknown.',
    'Only recognized leading declarations and paired procedure definitions are excluded from executable suites; other preamble forms are unresolved.',
    'Disconnected statements are retained where modeled without a reachability assertion; all original statements remain in the syntax tree.',
]


def build_standard_flow(artifact, *, source_revision):
    outer=artifact['standard_outer_grammar']; control=artifact['standard_control_grammar']
    transfer=artifact['standard_transfer_evidence']; operations=artifact['standard_operation_evidence']
    symbols=artifact['standard_symbol_evidence']
    statements={s['id']:s for s in artifact['statements']}
    tree={n['id']:n for n in artifact['structural_ast']['nodes']}
    blocks={b['id']:b for b in control['blocks']}
    by_open={b['open_statement_id']:b for b in blocks.values()}
    boundaries={sid for b in blocks.values() for sid in (b['close_statement_id'],b['else_statement_id']) if sid}
    units={u['open_statement_id']:u for u in outer['units']}
    ops={r['statement_id']:r for r in operations['statements']}
    transfers={r['statement_id']:r for r in transfer['transfers']}
    decls={r['statement_id']:r for r in symbols['declarations']}
    children=defaultdict(list)
    for r in control['statements']:
        sid=r['statement_id']
        if sid not in boundaries:
            children[(r['parent_block_id'] or r['unit_open_statement_id'],r.get('segment'))].append(sid)
    ordered=list(statements.values()); ends=[s['span']['end']['offset'] for s in ordered]; bad=set()
    for d in artifact['diagnostics']:
        a,b=d['span']['start']['offset'],d['span']['end']['offset']
        i=bisect_left(ends,a+1)
        while i<len(ordered) and ordered[i]['span']['start']['offset']<max(a+1,b):
            bad.add(ordered[i]['id']); i+=1
    bad.update(s['id'] for s in ordered if not s['terminated'])
    nodes={}; edges=[]; regions=[]; tasks=[]; exits={}
    def nid(sid): return 'ieee-flow:'+sid
    def node(ident,kind,name,rid,anchor=None):
        if ident in nodes: raise ValueError('Duplicate IEEE flow identity')
        nodes[ident]={'id':ident,'kind':kind,'name':name,'region_id':rid,'syntax_id':anchor}
        return ident
    def edge(a,b,kind,evidence,*anchors):
        edges.append({'id':f'ieee-flow-edge:{len(edges)+1}','source':a,'target':b,'kind':kind,
          'certainty':'unresolved' if kind=='unresolved' else 'candidate','evidence':evidence,
          'syntax_ids':list(dict.fromkeys(s for s in anchors if s is not None))})
    def unresolved(start,sid,rid,reason):
        target=node('ieee-unknown:'+start,'unresolved',reason,rid,sid)
        edge(start,target,'unresolved',reason,sid)
    def first(body,cont): return nid(body[0]) if body else cont
    def executable(body):
        # Only leading recognized declarations and paired nonexecuted procedure
        # declarations are removed, never a later malformed declaration.
        i=0
        while i<len(body):
            sid=body[i]; b=by_open.get(sid,{}); d=decls.get(sid,{})
            if sid in bad: break
            if (b.get('kind')=='procedure' and b['status']=='paired_envelopes_body_pending' or
                d.get('status')=='declaration_envelope_pending_payload' and d.get('symbol_ids')): i+=1
            else: break
        return body[i:]
    def region(anchor,closer,body,name,valid=True,procedure=False):
        rid='ieee-region:'+(anchor or 'fragment')
        entry=node(rid+':entry','entry','Entry candidate',rid,anchor)
        exit_id=node(rid+':exit','exit','Region end (not return proof)',rid,closer)
        regions.append({'id':rid,'name':name,'syntax_id':anchor,'entry_id':entry,'exit_id':exit_id})
        if not valid:
            unresolved(entry,anchor,rid,'Incomplete or malformed region; entry not established')
            return
        body=executable(body)
        if anchor is None:
            unresolved(entry,None,rid,'Fragment entry is not established')
        else:
            edge(entry,first(body,exit_id),'entry','Candidate normal entry after recognized preamble (§3.1, §6.7)',anchor)
        tasks.append((body,exit_id,rid,exit_id))
        if procedure: exits['block-'+anchor]=(exit_id,rid)
    for sid,u in units.items():
        if u['kind']=='program':
            region(sid,u['close_statement_id'],children[(sid,None)],'ATLAS program',
                   u['status']=='paired_boundaries_body_pending' and sid not in bad and u['close_statement_id'] not in bad)
    if children[(None,None)]: region(None,None,children[(None,None)],'Source fragment (entry not established)',True)
    for b in blocks.values():
        if b['kind']=='procedure' and not b['external']:
            sid=b['open_statement_id']; close=b['close_statement_id']
            region(sid,close,children[(b['id'],'body')],'Procedure '+sid,
                   b['status']=='paired_envelopes_body_pending' and sid not in bad and close not in bad,True)
    while tasks:
        body,cont,rid,exit_id=tasks.pop()
        for i,sid in enumerate(body):
            next_id=nid(body[i+1]) if i+1<len(body) else cont
            b=by_open.get(sid); t=transfers.get(sid,{}); op=ops.get(sid,{})
            kind=b['kind'] if b else None
            start=node(nid(sid),'condition' if kind=='if' else 'loop_header' if kind in ('while','for') else 'call' if t.get('kind')=='perform' else 'statement',tree[sid]['name'] or sid,rid,sid)
            if sid in bad:
                unresolved(start,sid,rid,'Source or grammar diagnostics prevent transfer modeling'); continue
            if b:
                close=b['close_statement_id']; marker=b['else_statement_id']
                if (kind not in ('if','while','for') or b['status']!='paired_envelopes_body_pending' or close in bad or marker in bad):
                    unresolved(start,sid,rid,'Unsupported or malformed structure; body preserved in AST'); continue
                c=node(nid(close),'statement',tree[close]['name'] or close,rid,close)
                exits[b['id']]=(next_id,rid)
                if kind=='if':
                    left=children[(b['id'],'then')]; right=children[(b['id'],'else')]
                    edge(start,first(left,c),'true','IF true segment (§10.1)',sid)
                    if marker:
                        m=node(nid(marker),'statement','ELSE',rid,marker)
                        edge(start,m,'false','IF alternative segment (§10.1)',sid,marker)
                        edge(m,first(right,c),'fallthrough','Alternative body candidate (§10.1)',marker)
                        tasks.append((right,c,rid,exit_id))
                    else: edge(start,c,'false','IF without alternative (§10.1)',sid,close)
                    edge(c,next_id,'fallthrough','IF completion (§10.1)',close)
                    tasks.append((left,c,rid,exit_id))
                else:
                    inner=children[(b['id'],'body')]; section='10.2' if kind=='while' else '10.3'
                    edge(start,first(inner,c),'true','Iteration body candidate (§'+section+')',sid)
                    edge(start,next_id,'false','Iteration completion candidate (§'+section+')',sid,close)
                    edge(c,start,'loop_back','Further iteration candidate (§'+section+')',close,sid)
                    tasks.append((inner,c,rid,exit_id))
            elif t.get('kind')=='finish' and t['status']=='finish_envelope_recognized':
                # Distinct terminal sink, not procedure return or normal region end.
                terminal=node('ieee-finish:'+sid,'synthetic','Test termination candidate (FINISH)',rid,sid)
                edge(start,terminal,'exit','FINISH stops testing (§10.6)',sid)
            elif t.get('kind')=='leave' and t['status']=='enclosing_target_candidate' and t.get('target_block_id') in exits and exits[t['target_block_id']][1]==rid:
                target,_=exits[t['target_block_id']]
                edge(start,target,'return' if blocks[t['target_block_id']]['kind']=='procedure' else 'break','Enclosing LEAVE candidate (§'+t['section']+')',sid,blocks[t['target_block_id']]['open_statement_id'])
            elif t:
                unresolved(start,sid,rid,'Transfer target or semantics pending: '+t['kind'])
            elif op.get('status')=='envelope_candidate_payload_pending' and op.get('family')!='macro':
                edge(start,next_id,'fallthrough','Normal completion candidate (§'+op['section']+'); payload/effects unverified',sid)
            else:
                unresolved(start,sid,rid,'Unsupported statement or unvalidated payload')
    return {'schema':CONTROL_FLOW_SCHEMA,'source_revision':source_revision,
            'analysis_kind':'candidate','coverage':'partial','configuration':{'model_version':1,'standard_profile':'ieee-716-1989'},
            'limitations':LIMITATIONS,'regions':regions,'nodes':list(nodes.values()),'edges':edges}
