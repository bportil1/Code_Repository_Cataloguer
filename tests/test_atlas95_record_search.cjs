const assert = require("node:assert/strict");
const {compile,page} = require("../code_analyzer/web/static/atlas_record_search.js");
const record = {id:"n-12",name:"Test Signal",kind:"declaration",status:"partial_candidate",
  path:"suite/main.as",parent:"root",source:"A",target:"B",type:"node",start_line:10,end_line:15};
assert(compile('name:"test signal" kind:decl line:12-20 path:main.as')(record));
assert(compile("SIGNAL partial root")(record));
assert(compile("type:node source:A target:B id:n-12")(record));
assert(!compile("line:16")(record));
assert(!compile("line:20-10")(record));
assert(!compile("kind:call")(record));
assert(!compile("line:invalid")(record));
assert(compile("unknown:value")({name:"unknown:value"}));
assert(compile("")(record));
assert.deepEqual(page([1,2,3],100,2),{start:2,items:[3],total:3});
assert.deepEqual(page([],100,2),{start:0,items:[],total:0});
assert.deepEqual(page([1,2,3],0,2),{start:0,items:[1,2],total:3});
console.log("ATLAS record search checks passed");
