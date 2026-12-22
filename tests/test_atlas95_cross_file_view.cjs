const assert = require("node:assert/strict");
const {project} = require("../code_analyzer/web/static/cross_file_view.js");
const result = {
  analysis_revision:"r",
  cross_file_candidates:{references:[
    {reference:{source_id:"a",local_id:"ref"},status:"ambiguous"},
    {reference:{source_id:"a",local_id:"missing"},status:"unresolved"},
    {reference:{source_id:"a",local_id:"not-drawn"},status:"ineligible"}]},
  graphs:{graph_view:{graph_view:{source_revision:"r",nodes:[
    {id:"a-ref"},{id:"b-def"},{id:"c-def"},{id:"a-missing"},{id:"other"}],
    edges:[{id:"local",source:"a-ref",target:"other"},
      {id:"cross1",source:"a-ref",target:"b-def"},{id:"cross2",source:"a-ref",target:"c-def"}]},
    evidence:[{id:"a-ref",kind:"node",source_id:"a",local_id:"ref"},
      {id:"a-missing",kind:"node",source_id:"a",local_id:"missing"},
      {id:"b-def",kind:"node",source_id:"b",local_id:"def"},
      {id:"c-def",kind:"node",source_id:"c",local_id:"def"},
      {id:"other",kind:"node",source_id:"a",local_id:"other"},
      {id:"local",kind:"edge"},{id:"cross1",kind:"cross_file_edge"},{id:"cross2",kind:"cross_file_edge"}]}}
};
const before = JSON.stringify(result);
const view = project(result);
assert.deepEqual(view.graph_view.nodes.map(n=>n.id),["a-ref","b-def","c-def","a-missing"]);
assert.deepEqual(view.graph_view.edges.map(e=>e.id),["cross1","cross2"]);
assert.equal(view.byNode.get("a-ref")[0].status,"ambiguous");
assert.equal(view.byNode.get("a-missing")[0].status,"unresolved");
assert.equal(view.missing,1);
assert.equal(JSON.stringify(result),before);
assert.equal(project({...result,analysis_revision:"other"}),null);
assert.equal(project({...result,cross_file_candidates:null}),null);
console.log("Cross-file projection checks passed");
