"""Production Python CFG: source-bound, statement-level, deliberately partial."""
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys

import pytest

from code_analyzer.source_analysis import python_syntax_response
from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex


def analyze(tmp_path, text):
    (tmp_path / 'a.py').write_text(text, encoding='utf-8')
    response = python_syntax_response('a.py', tmp_path)
    return response, response['snapshot']['provider_artifact']['control_flow']


class Model:
    def __init__(self, flow):
        self.flow = flow
        self.nodes = {n['id']: n for n in flow['nodes']}
        self.regions = {r['name']: r for r in flow['regions']}

    def at(self, line, kind=None, region=None):
        matches = [n for n in self.nodes.values() if n['navigation_span'] is not None
                   and n['navigation_span']['start']['line'] == line
                   and (kind is None or n['kind'] == kind)
                   and (region is None or n['region_id'] == self.regions[region]['id'])]
        assert len(matches) == 1, matches
        return matches[0]['id']

    def outgoing(self, nid):
        return [(e['kind'], e['target'], e['certainty']) for e in self.flow['edges'] if e['source'] == nid]

    def connects(self, source, kind, target, certainty='static'):
        assert (kind, target, certainty) in self.outgoing(source)


def test_branches_returns_and_region_isolation(tmp_path):
    text = 'def f(x):\n    if x:\n        return 1\n    elif x is None:\n        return 2\n    else:\n        x = 3\n    return x\ny = f(0)\n'
    response, flow = analyze(tmp_path, text)
    m = Model(flow); region = 'FunctionDef: f'; r = m.regions[region]
    condition = m.at(2, 'condition'); second = m.at(4, 'condition')
    m.connects(r['entry_id'], 'entry', condition)
    m.connects(condition, 'true', m.at(3)); m.connects(condition, 'false', second)
    m.connects(second, 'true', m.at(5)); m.connects(second, 'false', m.at(7))
    m.connects(m.at(7), 'fallthrough', m.at(8))
    for line in (3, 5, 8):
        assert m.outgoing(m.at(line)) == [('return', r['exit_id'], 'static')]
    m.connects(m.at(1, 'statement', 'Module'), 'fallthrough', m.at(9))
    assert all(m.nodes[e['source']]['region_id'] == m.nodes[e['target']]['region_id'] for e in flow['edges'])
    assert flow['source_revision'] == response['ast_graph_view']['source_revision']
    assert flow['coverage'] == 'partial'
    assert response['control_flow_view']['source_revision'] == flow['analysis_revision']
    assert all(not e['traceable'] for e in response['control_flow_view']['edges'])
    assert python_syntax_response('a.py', tmp_path) == response


def test_nested_loop_else_break_continue_and_back_edges(tmp_path):
    _, flow = analyze(tmp_path, 'for x in xs:\n    while x:\n        if a: break\n        if b: continue\n        x -= 1\n    else:\n        if c: continue\n    y = x\nelse:\n    z = 0\nfinish()\n')
    m = Model(flow); outer = m.at(1, 'loop_header'); inner = m.at(2, 'loop_header')
    # Same-line If and Break/Continue are distinct syntax occurrences.
    m.connects(m.at(3, 'statement'), 'break', m.at(8))
    m.connects(m.at(4, 'statement'), 'continue', inner)
    m.connects(m.at(5), 'loop_back', inner)
    m.connects(inner, 'false', m.at(7, 'condition'))
    m.connects(m.at(7, 'statement'), 'continue', outer)
    m.connects(m.at(8), 'loop_back', outer)
    m.connects(outer, 'false', m.at(10))
    m.connects(m.at(10), 'fallthrough', m.at(11))


def test_outer_break_bypasses_else(tmp_path):
    _, flow = analyze(tmp_path, 'for x in xs:\n    break\nelse:\n    fallback()\nfinish()\n')
    m = Model(flow)
    m.connects(m.at(2), 'break', m.at(5))
    m.connects(m.at(1), 'false', m.at(4))
    assert all(t != m.at(4) for _, t, _ in m.outgoing(m.at(2)))


def test_explicit_raise_handler_else_and_outer_propagation(tmp_path):
    _, flow = analyze(tmp_path, 'try:\n    try:\n        if flag:\n            raise ValueError()\n        x = 1\n    except ValueError:\n        raise OtherError()\n    else:\n        done()\nexcept OtherError:\n    recovered()\nfinally_missing = 1\n')
    m = Model(flow); inner = m.at(2, 'dispatch'); outer = m.at(1, 'dispatch')
    m.connects(m.at(4), 'raise', inner)
    m.connects(inner, 'exception', m.at(6, 'handler'), 'candidate')
    m.connects(inner, 'exception', outer, 'candidate')
    m.connects(m.at(7), 'raise', outer)
    m.connects(m.at(5), 'fallthrough', m.at(9))
    m.connects(m.at(9), 'fallthrough', m.at(12))
    m.connects(outer, 'exception', m.at(10, 'handler'), 'candidate')
    m.connects(outer, 'exception', m.regions['Module']['exit_id'], 'candidate')
    assert all(e['kind'] != 'exception' for e in flow['edges'] if e['source'] == m.at(5))


def test_assertion_and_bare_handler(tmp_path):
    _, flow = analyze(tmp_path, 'try:\n    assert flag\nexcept:\n    recover()\nfinish()\n')
    m = Model(flow); dispatch = m.at(1, 'dispatch')
    m.connects(m.at(2, 'condition'), 'true', m.at(5))
    m.connects(m.at(2, 'condition'), 'false', m.at(2, 'synthetic'))
    m.connects(m.at(2, 'synthetic'), 'raise', dispatch)
    assert m.outgoing(dispatch) == [('exception', m.at(3, 'handler'), 'candidate')]
    m.connects(m.at(4), 'fallthrough', m.at(5))


@pytest.mark.parametrize('source,kind', [
    ('try:\n    x=1\nfinally:\n    cleanup()\n', 'Try'),
    ('with manager():\n    work()\n', 'With'),
    ('match x:\n    case 1: pass\n', 'Match'),
    pytest.param('try:\n    work()\nexcept* ValueError:\n    recover()\n', 'TryStar',
                 marks=pytest.mark.skipif(sys.version_info < (3, 11), reason='Exception groups require Python 3.11')),
    ('break\n', 'Break'), ('return 1\n', 'Return'),
])
def test_unsupported_boundaries_never_fabricate_fallthrough(tmp_path, source, kind):
    _, flow = analyze(tmp_path, source + 'after()\n')
    m = Model(flow); current = next(n['id'] for n in m.nodes.values() if n['name'] == kind)
    assert len(m.outgoing(current)) == 1
    transfer, target, certainty = m.outgoing(current)[0]
    assert transfer == certainty == 'unresolved'
    assert m.nodes[target]['kind'] == 'unresolved'
    assert not m.outgoing(target)
    assert any(kind in text for text in flow['limitations'])


def test_suspension_does_not_contaminate_parent_definition(tmp_path):
    _, flow = analyze(tmp_path, 'async def f():\n    x = await request()\n    return x\ndef g():\n    yield 1\nx = 0\n')
    m = Model(flow)
    m.connects(m.at(1, 'statement'), 'fallthrough', m.at(4, 'statement'))
    m.connects(m.at(4, 'statement'), 'fallthrough', m.at(6))
    for line in (2, 5):
        m.connects(m.at(line, 'statement'), 'unresolved', m.at(line, 'unresolved'), 'unresolved')


def test_unreachable_statements_are_retained_not_connected_after_return(tmp_path):
    _, flow = analyze(tmp_path, 'def f():\n    return 1\n    after()\n')
    m = Model(flow)
    assert not any(e['target'] == m.at(3) for e in flow['edges'])
    assert m.outgoing(m.at(2)) == [('return', m.regions['FunctionDef: f']['exit_id'], 'static')]


def test_no_model_on_syntax_error_and_empty_file(tmp_path):
    (tmp_path/'a.py').write_text('def broken(:\n')
    invalid = python_syntax_response('a.py', tmp_path)
    assert 'control_flow_view' not in invalid
    assert invalid['snapshot']['diagnostics']
    _, flow = analyze(tmp_path, '')
    m = Model(flow); r = m.regions['Module']
    m.connects(r['entry_id'], 'entry', r['exit_id'])


def test_no_fixed_statement_ceiling_and_exact_unicode_source(tmp_path):
    text = 'é = "😀"\n' + 'x = 1\n' * 5100
    response, flow = analyze(tmp_path, text)
    assert len(flow['nodes']) == 5103 and len(flow['edges']) == 5102
    span = Model(flow).nodes[Model(flow).at(1)]['navigation_span']
    assert text[span['start']['offset']:span['end']['offset']] == 'é = "😀"'
    assert len(response['control_flow_view']['nodes']) == len(flow['nodes'])


def test_real_group_index_and_shared_graph(tmp_path):
    (tmp_path/'a.py').write_text('while flag:\n    if x: break\n    else: continue\n')
    (tmp_path/'b.py').write_text('def broken(:\n')
    manifest = resolve_source_scope(tmp_path, {'mode':'repository','language':'python'})
    index = SourceIndex(tmp_path)
    result = analyze_and_index_group(index, {'scope':manifest['scope'],'selection_id':manifest['selection_id']})
    assert result['source_index']['state'] == 'indexed'
    assert result['control_flow_coverage'] == {'files_with_model':1,'files_in_scope':2,'partial_models':1}
    row = index.lookup_group(result['analysis_revision'], lens='control_flow_view', kind='loop_header')['items'][0]
    assert row['evidence']['syntax_anchor']['kind'] == 'While'
    edges = index.lookup_group(result['analysis_revision'], collection='edges', lens='control_flow_view', kind='control_break')['items']
    assert len(edges) == 1 and edges[0]['evidence']['provider_record']['certainty'] == 'static'
    module = os.environ.get('PAH_SHARED_GRAPH_MODULE')
    if not module or not Path(module).is_file() or not shutil.which('node'):
        return  # Index behavior remains tested without optional renderer.
    view = result['graphs']['control_flow_view']['graph_view']
    script = """import fs from 'node:fs';import {pathToFileURL} from 'node:url';
const api=await import(pathToFileURL(process.argv[1]).href);
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const view=api.validateInteractiveGraphView(input);
if(view.nodes.length!==input.nodes.length||view.edges.length!==input.edges.length)throw Error('Lost records');"""
    run = subprocess.run(['node','--input-type=module','-e',script,module], input=json.dumps(view), text=True,capture_output=True)
    assert run.returncode == 0, run.stderr
