"""Authored fixtures; reviewed-group identity evidence is not a linker."""
from copy import deepcopy

import pytest

from code_analyzer import group_analysis as group
from code_analyzer.atlas_standard_group import POLICY, resolve_standard_group
from code_analyzer.atlas_group_resolution import POLICY as GENERIC_POLICY
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex
from code_analyzer.analysis_snapshot import validate_analysis_snapshot


def write(root, file, *lines):
    (root / file).write_text(''.join('        '+line+'\n' for line in lines))


def program(root, file, *lines):
    write(root, file, 'BEGIN, ATLAS PROGRAM$', *lines, 'FINISH$', 'TERMINATE, ATLAS PROGRAM$')


def module(root, file, *lines):
    name = file.split('.')[0]
    write(root, file, f"BEGIN, ATLAS MODULE '{name}'$", *lines, f"TERMINATE, ATLAS MODULE '{name}'$")


def request(root, **settings):
    m = resolve_source_scope(root, {'mode':'repository', 'language':'atlas'})
    return {'scope':m['scope'], 'selection_id':m['selection_id'], 'dialect':{'profile':'ieee-716-1989'}, **settings}


def analyze(root):
    return group.analyze_source_group(root, request(root))


def outcomes(result):
    return {r['reference']['name']:r for r in result['cross_file_candidates']['references']}


def test_explicit_multiple_labels_graph_and_snapshot(tmp_path):
    program(tmp_path,'main.as', "DECLARE, EXTERNAL, VARIABLE, 'A', 'B' IS INTEGER$")
    module(tmp_path,'provider.as', "DECLARE, GLOBAL, VARIABLE, 'A', 'B' IS INTEGER$")
    req = request(tmp_path)
    result = group.analyze_and_index_group(SourceIndex(tmp_path), req)
    assert result['source_index']['state']=='indexed', result['source_index']
    assert result['cross_file_policy']==POLICY
    r = outcomes(result)
    assert set(r)=={"'A'","'B'"}
    assert all(v['status']=='unique_candidate' and not v['membership_verified'] for v in r.values())
    assert all(v['semantic_status']=='unverified' for v in r.values())
    assert result['cross_file_candidates']['summary']['candidate_edge_count']==2
    assert result['cross_file_candidates']['summary']['file_dependency_count']==1
    cross = [e for e in result['graphs']['graph_view']['evidence'] if e['kind']=='cross_file_edge']
    assert len({e['id'] for e in cross})==2
    for e in cross:
        for ep in (e['cross_file_record']['reference'],e['cross_file_record']['target']):
            row = next(row for row in result['files'] if row['source_id']==ep['source_id'])
            assert row['analysis']['source_view']['text'][ep['span']['start']['offset']:ep['span']['end']['offset']]==ep['name']
    assert len(result['system_graph']['graph_view']['edges'])==1
    assert result['relationship_evidence']['summary']['cross_file_dependency_candidates']==2
    validate_analysis_snapshot(result)
    index = SourceIndex(tmp_path)
    loaded = index.load_group_snapshot(result['analysis_revision'])
    assert loaded['group']=={k:v for k,v in result.items() if k!='source_index'}
    assert index.lookup_group(result['analysis_revision'], collection='edges', kind='candidate_cross_file_reference')['total']==2
    audit = index.audit_group_snapshot(result['analysis_revision'], snapshot_id=result['analysis_snapshot']['snapshot_id'],
                                       selection={'lens':'graph_view','kind':'edge','id':cross[0]['id']})
    assert audit['index_consistent'] and audit['selection']['mapping']==cross[0]
    disabled = group.analyze_source_group(tmp_path,{**req,'cross_file_policy':'disabled'})
    assert not disabled['cross_file_resolution'] and disabled['files']==result['files']
    assert disabled['analysis_revision']!=result['analysis_revision']
    with pytest.raises(ValueError): group.analyze_source_group(tmp_path,{**req,'cross_file_policy':GENERIC_POLICY})


def test_external_procedure_and_local_call_chain(tmp_path):
    program(tmp_path,'main.as', "DEFINE, 'P', EXTERNAL, PROCEDURE$", "END, 'P'$", "PERFORM, 'P'$")
    module(tmp_path,'provider.as', "DEFINE, 'P', GLOBAL, PROCEDURE$", 'RESET, TIMER ALL$', "END, 'P'$")
    result=analyze(tmp_path)
    r=outcomes(result)["'P'"]
    assert r['status']=='unique_candidate' and r['reference']['kind']=='procedure'
    assert not r['type_or_signature_verified']
    call=next(x for x in result['relationship_evidence']['records'] if x['kind']=='call' and x['basis']=='ieee_source_local_candidate')
    assert call['targets'][0]['local_id']==r['reference']['local_id']
    assert call['source']['source_id']==call['targets'][0]['source_id']


def test_case_significant_identity_ambiguity_kind_mismatch_and_no_implicit_lookup(tmp_path):
    program(tmp_path,'main.as', "DECLARE, EXTERNAL, TYPE, 'Ab C' IS INTEGER$",
            "DECLARE, EXTERNAL, TYPE, 'missing' IS INTEGER$", "DECLARE, EXTERNAL, TYPE, 'K' IS INTEGER$",
            "DECLARE, EXTERNAL, TYPE, 'ABCDEFGHIJKLMNOPZ' IS INTEGER$", "DECLARE, VARIABLE, 'X' IS 'LOCALTYPE'$")
    module(tmp_path,'one.as', "DECLARE, GLOBAL, TYPE, 'AbC' IS INTEGER$", "DECLARE, GLOBAL, VARIABLE, 'K' IS INTEGER$",
           "DECLARE, GLOBAL, TYPE, 'ABCDEFGHIJKLMNOPQ' IS INTEGER$", "DECLARE, TYPE, 'LOCALTYPE' IS INTEGER$")
    module(tmp_path,'two.as', "DECLARE, GLOBAL, TYPE, 'Ab C' IS INTEGER$", "DECLARE, GLOBAL, TYPE, 'MISSING' IS INTEGER$")
    r=outcomes(analyze(tmp_path))
    assert r["'Ab C'"]['status']=='ambiguous' and len(r["'Ab C'"]['targets'])==2
    assert r["'missing'"]['status']=='unresolved'
    assert r["'K'"]['status']=='kind_mismatch' and len(r["'K'"]['incompatible_kind_candidates'])==1
    assert r["'ABCDEFGHIJKLMNOPZ'"]['status']=='unique_candidate'
    assert "'LOCALTYPE'" not in r


def test_local_suppression_partial_stale_and_invalid_units(tmp_path):
    program(tmp_path,'main.as', "DECLARE, EXTERNAL, TYPE, 'T' IS INTEGER$")
    with (tmp_path/'main.as').open('a') as f:
        f.write("        BEGIN, ATLAS MODULE 'L'$\n        DECLARE, GLOBAL, TYPE, 'T' IS INTEGER$\n        TERMINATE, ATLAS MODULE 'L'$\n")
    module(tmp_path,'remote.as', "DECLARE, GLOBAL, TYPE, 'T' IS INTEGER$")
    result=analyze(tmp_path); r=outcomes(result)["'T'"]
    assert r['status']=='local_candidates_present' and not r['targets'] and len(r['suppressed_remote_candidates'])==1
    program(tmp_path,'main.as', "DECLARE, EXTERNAL, TYPE, 'T' IS INTEGER$")
    result=analyze(tmp_path)
    partial=resolve_standard_group(result['files'], complete=False)
    assert partial['references'][0]['status']=='partial_candidates'
    files=deepcopy(result['files']); next(row for row in files if row['path']=='remote.as')['status']='stale'
    partial=resolve_standard_group(files, complete=False)
    assert partial['references'][0]['status']=='partial_unresolved' and not partial['references'][0]['targets']
    write(tmp_path,'remote.as', "BEGIN, ATLAS MODULE 'M'$", "DECLARE, GLOBAL, TYPE, 'T' IS INTEGER$")
    assert outcomes(analyze(tmp_path))["'T'"]['status']=='unresolved'
