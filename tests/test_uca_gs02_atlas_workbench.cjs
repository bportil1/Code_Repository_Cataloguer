const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {pathToFileURL} = require('node:url');
const source = fs.readFileSync(path.join(__dirname, '../code_analyzer/web/static/atlas.js'), 'utf8');
const sharedPath = process.env.PAH_SHARED_GRAPH_MODULE || path.resolve(__dirname, '../../PAH_Shared/src/pah_shared/static/interactive_graph_view.mjs');
class Element {
  constructor(name,doc){this.name=name;this.ownerDocument=doc;this.children=[];this.listeners={};this.attrs={};this.value='';this.hidden=false;this.disabled=false;this.style={};this.parent=null;this.scrollTop=0;}
  setAttribute(k,v){this.attrs[k]=v;}
  setSelectionRange(a,b){this.selectionStart=a;this.selectionEnd=b;}
  getAttribute(k){return this.attrs[k]??null;}
  removeAttribute(k){delete this.attrs[k];}
  appendChild(c){if(c.parent)c.remove();this.children.push(c);c.parent=this;return c;}
  append(...c){c.forEach(x=>this.appendChild(x));}
  remove(){if(this.parent){this.parent.children=this.parent.children.filter(x=>x!==this);this.parent=null;}}
  replaceChildren(...c){this.children.forEach(x=>x.parent=null);this.children=[];this.append(...c);}
  getBoundingClientRect(){return {left:0,top:0,right:1000,bottom:580,width:1000,height:580};}
  setPointerCapture(){}
  closest(){return this.attrs['data-node-id']||this.attrs['data-edge-id']?this:null;}
  querySelectorAll(){return this.children;}
  set textContent(v){this.text=String(v);this.replaceChildren();}
  get textContent(){return this.text||'';}
  addEventListener(k,f){this.listeners[k]=f;}
  fire(k,event={}){return this.listeners[k]?.(event);}
}
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const response=data=>({ok:true,json:async()=>data});
function fixture(file){
  const raw={id:'stmt-1',kind:'statement',statement_id:'stmt-1',name:'TEST',span:{start:{line:1,column:1,offset:0},end:{line:1,column:12,offset:11}}};
  const op={id:'op-1',kind:'operation_candidate',statement_id:'stmt-1',name:'test',span:{start:{line:1,column:7,offset:6},end:{line:1,column:11,offset:10}}};
  const edge={id:'edge-1',source:'stmt-1',target:'op-1',relationship:'candidate_operation_annotation',evidence:'heuristic'};
  const snapshot={language:'atlas',relative_path:file,provider_id:'atlas',source_sha256:file+'-digest',diagnostics:[],items:[{id:raw.id,name:'TEST',kind:'statement',start_line:1,end_line:1,confidence:'unverified'},{id:op.id,name:'test',kind:'operation_candidate',start_line:1,end_line:1,confidence:'unverified'}],provider_artifact:{graph:{nodes:[raw,op],edges:[edge]},statements:[{id:'stmt-1',text:'<img> TEST$'}]}};
  const graph_view={schema:'pah-shared.graph-view@1',view_id:file,source_revision:file+'-revision',graph_role:'candidate',nodes:[{id:raw.id},{id:op.id}],edges:[{id:edge.id}]};
  return {snapshot,graph_view,source_view:{relative_path:file,source_sha256:snapshot.source_sha256,encoding:'utf-8',text:'<img> TEST$'}};
}
async function harness(inventory = null){
  const elements=new Map();const element=id=>{if(!elements.has(id))elements.set(id,new Element("div",doc));return elements.get(id);};
  const el=id=>element('atlas-'+id);const requests=[],mounts=[],loads=[],verifications=[];
  const frames=new Map();let frameId=0;
  const downloads=[], revoked=[];
  const window={listeners:{},setTimeout(fn){fn();},location:{origin:'http://127.0.0.1'},addEventListener(k,f){this.listeners[k]=f;},removeEventListener(k,f){if(this.listeners[k]===f)delete this.listeners[k];},requestAnimationFrame(f){frames.set(++frameId,f);return frameId;},cancelAnimationFrame(id){frames.delete(id);},CodeAnalyzerSharedGraph:{load(){const next=deferred();loads.push(next);return next.promise;}}};
  const api={mountInteractiveGraphWorkbench(host,view,options){const m={host,view,options,selections:[],viewer:{select(kind,id,opts){m.selections.push({kind,id,opts});},overview(){m.selections.push({kind:"overview"});}},destroyed:false,destroy(){this.destroyed=true;}};mounts.push(m);host.appendChild(new Element());return m;}};
  const fetch=async(url,opts)=>{if(inventory && url.includes("/files?"))return response(inventory(url));if(url.startsWith('/api/atlas/files?'))return response({paths:['a.as','b.as'],total:2,offset:0,repository:'repo',has_more:false});if(url.startsWith('/api/python-syntax/files?'))return response({paths:['a.py','b.py'],total:2,offset:0,repository:'repo',has_more:false});const d=deferred();const body=JSON.parse(opts.body);if(url.endsWith('/verify-source')){verifications.push({url,...body,...d});return d.promise;}requests.push({url,...body,...d});return d.promise;};
  const doc={defaultView:window,fullscreenEnabled:false,getElementById:element,createElement(n){const el=new Element(n,this);if(n==='a')el.click=()=>downloads.push({href:el.href,filename:el.download});return el;},createElementNS(_ns,n){return new Element(n,this);},addEventListener(){},removeEventListener(){}};
  doc.body=new Element("body",doc);
  const URL={createObjectURL(){return "blob:local-export";},revokeObjectURL(url){revoked.push(url);}};
  vm.runInNewContext(source,{document:doc,window,fetch,URLSearchParams,URL});
  await flush();
  const select=i=>el('file-list').children[i].fire('click');
  const run=async()=>{el('analyze').fire('click');await flush();};
  const complete=async(i,file,data=fixture(file))=>{requests[i].resolve(response(data));await flush();};
  const verified=async(i, data=null)=>{const v=verifications[i];v.resolve(response(data || {relative_path:v.path,source_sha256:v.source_sha256}));await flush();};
  const flushFrames=()=>{let rounds=0;while(frames.size){assert.ok(++rounds<10000);const pending=[...frames];frames.clear();pending.forEach(([,f])=>f());}};
  return {el,window,api,requests,mounts,loads,verifications,verified,select,run,complete,flushFrames,frames,downloads,revoked};
}
test('mounts full graph with original evidence and clears old graph on source selection',async()=>{
  const h=await harness();h.select(0);await h.run();await h.complete(0,'a.as');h.loads[0].resolve(h.api);await flush();
  const m=h.mounts[0];assert.equal(m.view.nodes.length,2);assert.equal(m.options.allowProgressiveRendering,true);
  assert.equal(h.el('graph-host').hidden,false);assert.equal(h.el('node-list').children.length,1);
  const event={view_id:m.view.view_id,source_revision:m.view.source_revision,graph_role:m.view.graph_role};
  m.options.onSelect({...event,kind:'edge',id:'edge-1'});
  const evidence=JSON.parse(h.el('graph-evidence').textContent);assert.equal(evidence.record.evidence,'heuristic');assert.equal(evidence.source.statement_text,'<img> TEST$');
  m.options.onSelect({...event,kind:'node',id:'stmt-1'});assert.equal(JSON.parse(h.el('graph-evidence').textContent).record.id,'stmt-1');
  h.select(1);assert.equal(m.destroyed,true);assert.equal(h.el('graph-host').hidden,true);assert.equal(h.el('node-list').children.length,0);
  m.options.onSelect({...event,kind:'node',id:'stmt-1'});assert.equal(h.el('graph-evidence').textContent,'');
});
test('stale parser and module responses never overwrite a newly selected file',async()=>{
  const h=await harness();h.select(0);await h.run();h.select(1);await h.run();await h.complete(0,'a.as');assert.equal(h.loads.length,0);
  await h.complete(1,'b.as');h.select(0);await h.run();await h.complete(2,'a.as');h.loads[0].resolve(h.api);await flush();assert.equal(h.mounts.length,0);
  h.loads[1].resolve(h.api);await flush();assert.equal(h.mounts.length,1);assert.equal(h.mounts[0].view.view_id,'a.as');
});
test('missing renderer is visible, table survives, retry and page restore work',async()=>{
  const h=await harness();h.select(0);await h.run();await h.complete(0,'a.as');h.loads[0].reject(new Error('missing asset'));await flush();
  assert.match(h.el('graph-status').textContent,/missing asset/);assert.equal(h.el('graph-retry').hidden,false);assert.equal(h.el('node-list').children.length,1);
  h.el('graph-retry').fire('click');h.loads[1].resolve(h.api);await flush();assert.equal(h.mounts.length,1);
  h.window.listeners.pagehide();assert.equal(h.mounts[0].destroyed,true);h.window.listeners.pageshow({persisted:true});h.loads[2].resolve(h.api);await flush();assert.equal(h.mounts.length,2);
});

test('actual Python projection validates against installed shared graph contract', {skip:!fs.existsSync(sharedPath)}, async()=>{
  const {spawnSync}=require('node:child_process');
  const shared=await import(pathToFileURL(sharedPath).href);
  const python=spawnSync(process.env.PYTHON || 'python', ['-c', `
import json, tempfile
from pathlib import Path
from code_analyzer.atlas_graph_presentation import atlas_graph_view
from code_analyzer.language_providers.navigation import build_navigation_snapshot
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    (root / 'sample.as').write_text('TEST ALPHA$\\nMEASURE VOLTAGE$\\nEND$\\n')
    print(json.dumps(atlas_graph_view(build_navigation_snapshot('sample.as', root, include_provider_artifact=True))))
`], {cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);
  const validated=shared.validateInteractiveGraphView(JSON.parse(python.stdout));
  assert.equal(validated.nodes.length,4);assert.equal(validated.edges.length,3);
  assert.ok(validated.edges.every(edge=>!edge.traceable));
});

function row(h,i){return h.el('node-list').children[0].children[1].children[i];}
function rowClick(h,i){row(h,i).children[0].children[0].fire('click');}
function event(m,kind,id){return {view_id:m.view.view_id,source_revision:m.view.source_revision,graph_role:m.view.graph_role,kind,id};}
test('table, graph, endpoints and source selection use identical record IDs',async()=>{
  const h=await harness();h.select(0);await h.run();await h.complete(0,'a.as');h.loads[0].resolve(h.api);await flush();
  const m=h.mounts[0];rowClick(h,1);await flush();
  assert.equal(m.selections.at(-1).id,'op-1');assert.equal(m.selections.at(-1).opts.emitSelection,false);
  assert.equal(row(h,1).attrs['aria-selected'],'true');assert.equal(h.el('source-excerpt').hidden,true);
  await h.verified(0);assert.equal(h.el('source-excerpt').textContent,'TEST');
  m.options.onSelect(event(m,'edge','edge-1'));await h.verified(1);assert.equal(row(h,0).attrs['aria-selected'],'true');
  h.el('edge-endpoints').children[1].fire('click');await h.verified(2);assert.equal(row(h,1).attrs['aria-selected'],'true');
  assert.equal(JSON.parse(h.el('graph-evidence').textContent).record.id,'edge-1');
  h.el('source-text').setSelectionRange(7,7);h.el('source-locate').fire('click');
  assert.match(h.el('source-matches').children[0].textContent,/2 overlapping/);
  h.el('source-matches').children[1].fire('click');await h.verified(3);assert.equal(m.selections.at(-1).id,'stmt-1');
});
test('source offsets account for CRLF, CR and supplementary characters',async()=>{
  const h=await harness();const data=fixture('a.as');data.source_view.text='😀\r\nTEST\rEND$';
  data.snapshot.provider_artifact.graph.nodes[1].span={start:{line:2,column:1,offset:3},end:{line:2,column:5,offset:7}};
  h.select(0);await h.run();await h.complete(0,'a.as',data);h.loads[0].resolve(h.api);await flush();
  rowClick(h,1);await h.verified(0);assert.equal(h.el('source-text').value,'😀\nTEST\nEND$');
  assert.equal(h.el('source-text').selectionStart,3);assert.equal(h.el('source-text').selectionEnd,7);assert.equal(h.el('source-excerpt').textContent,'TEST');
});
test('out-of-order revisions, changed source and source switching fail closed',async()=>{
  const h=await harness();h.select(0);await h.run();await h.complete(0,'a.as');h.loads[0].resolve(h.api);await flush();
  rowClick(h,0);rowClick(h,1);await h.verified(1);await h.verified(0);assert.equal(h.el('source-excerpt').textContent,'TEST');
  rowClick(h,0);h.verifications[2].resolve({ok:false,json:async()=>({error:'changed'})});await flush();
  assert.equal(h.el('source-text').hidden,true);assert.equal(h.el('source-excerpt').hidden,true);assert.match(h.el('source-status').textContent,/historical/);
  h.select(1);await h.run();await h.complete(1,'b.as');h.loads[1].resolve(h.api);await flush();rowClick(h,0);
  h.select(0);await h.verified(3);assert.equal(h.el('source-text').hidden,true);assert.equal(h.el('source-excerpt').hidden,true);
});
test('table selection works without graph renderer and is restored on retry',async()=>{
  const h=await harness();h.select(0);await h.run();await h.complete(0,'a.as');h.loads[0].reject(new Error('unavailable'));await flush();
  rowClick(h,1);await h.verified(0);assert.equal(h.el('source-excerpt').textContent,'TEST');
  h.el('graph-retry').fire('click');h.loads[1].resolve(h.api);await flush();assert.equal(h.mounts[0].selections.at(-1).id,'op-1');
});

test('real shared workbench synchronizes ATLAS source and structural records', {skip:!fs.existsSync(sharedPath)}, async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);
  const {spawnSync}=require('node:child_process');
  const python=spawnSync(process.env.PYTHON||'python',['-c',`
import json,tempfile
from pathlib import Path
from code_analyzer.atlas_graph_presentation import atlas_graph_view
from code_analyzer.language_providers.navigation import build_navigation_snapshot
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder); text='TEST ALPHA$\\r\\nMEASURE VOLTAGE$\\nEND$'
    (root/'a.as').write_bytes(text.encode())
    snapshot=build_navigation_snapshot('a.as',root,include_provider_artifact=True)
    print(json.dumps(dict(snapshot=snapshot,graph_view=atlas_graph_view(snapshot),source_view=dict(relative_path='a.as',source_sha256=snapshot['source_sha256'],encoding='utf-8',text=text))))
`],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);const data=JSON.parse(python.stdout);
  const h=await harness();h.select(0);await h.run();await h.complete(0,'a.as',data);
  let real;h.loads[0].resolve({mountInteractiveGraphWorkbench(...args){real=shared.mountInteractiveGraphWorkbench(...args);return real;}});await flush();h.flushFrames();
  assert.ok(real);assert.equal(real.viewer.coverage.rendered_nodes,4);
  const op=data.snapshot.provider_artifact.graph.nodes.find(n=>n.kind==='operation_candidate');
  const index=data.snapshot.items.findIndex(n=>n.id===op.id);
  rowClick(h,index);await h.verified(0);h.flushFrames();assert.equal(real.viewer.selection.id,op.id);
  assert.match(h.el('source-excerpt').textContent,/MEASURE/);
  const edge=data.graph_view.edges.find(e=>e.target===op.id);
  real.viewer.select('edge',edge.id);await h.verified(1);h.flushFrames();
  assert.equal(JSON.parse(h.el('graph-evidence').textContent).record.id,edge.id);
  h.el('edge-endpoints').children[1].fire('click');await h.verified(2);
  assert.equal(real.viewer.selection.id,edge.id);assert.equal(row(h,index).attrs['aria-selected'],'true');
  real.viewer.overview();h.flushFrames();assert.equal(h.el('source-excerpt').hidden,true);
  h.select(1);assert.equal(h.el('graph-host').children.length,0);assert.equal(h.frames.size,0);
});

test('diagnostic location is linked to its own span without inventing a graph node',async()=>{
  const h=await harness();const data=fixture('a.as');data.snapshot.diagnostics=['TEST_WARNING: candidate'];
  data.snapshot.provider_artifact.diagnostics=[{code:'TEST_WARNING',message:'candidate',span:{start:{line:1,column:7,offset:6},end:{line:1,column:11,offset:10}}}];
  h.select(0);await h.run();await h.complete(0,'a.as',data);h.loads[0].resolve(h.api);await flush();
  h.el('diagnostics').children[0].children[0].fire('click');await h.verified(0);
  assert.equal(h.mounts[0].selections.at(-1).kind,'overview');assert.equal(row(h,0).attrs['aria-selected'],'false');
  assert.equal(h.el('source-excerpt').textContent,'TEST');assert.equal(JSON.parse(h.el('graph-evidence').textContent).diagnostic.code,'TEST_WARNING');
});
test('mismatched source snapshot is rejected before graph or table presentation',async()=>{
  const h=await harness();const data=fixture('a.as');data.source_view.source_sha256='wrong';
  h.select(0);await h.run();await h.complete(0,'a.as',data);assert.equal(h.loads.length,0);
  assert.equal(h.el('source-text').hidden,true);assert.equal(h.el('node-list').children.length,0);assert.match(h.el('analysis-status').textContent,/does not match/);
});


test('explicit dialect selection invalidates an in-flight result and sends settings', async()=>{
  const h=await harness(); h.select(0); await h.run();
  assert.deepEqual(h.requests[0].dialect,{profile:'dollar'});
  h.el('dialect-profile').value='semicolon'; h.el('dialect-profile').fire('change');
  assert.match(h.el('analysis-status').textContent,/settings changed/i);
  await h.complete(0,'a.as'); assert.equal(h.loads.length,0);
  h.el('dialect-options').value='{"line_comments":["//"],"strict":true}'; h.el('dialect-options').fire('input');
  await h.run(); assert.deepEqual(h.requests[1].dialect,{profile:'semicolon',line_comments:['//'],strict:true});
  await h.complete(1,'a.as'); h.loads[0].resolve(h.api); await flush();
  assert.equal(h.mounts.length,1);
  h.el('dialect-options').value='[]'; h.el('dialect-options').fire('input');
  assert.equal(h.mounts[0].destroyed,true); await h.run();
  assert.equal(h.requests.length,2); assert.match(h.el('analysis-status').textContent,/JSON object/);
});

test('actual detailed syntax graph and table switch together, with verified token and block evidence', {skip:!fs.existsSync(sharedPath)}, async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);
  const {spawnSync}=require('node:child_process');
  const python=spawnSync(process.env.PYTHON||'python',['-c',`
import json,tempfile
from pathlib import Path
from code_analyzer.atlas_graph_presentation import atlas_graph_view
from code_analyzer.syntax_tree_presentation import syntax_tree_graph_view
from code_analyzer.language_providers.navigation import build_navigation_snapshot
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder); text='BEGIN A$\\r\\nMEASURE (X)$\\nEND$'
    (root/'a.as').write_bytes(text.encode())
    snapshot=build_navigation_snapshot('a.as',root,include_provider_artifact=True)
    graph=atlas_graph_view(snapshot)
    tree=syntax_tree_graph_view(snapshot['provider_artifact']['structural_ast'],relative_path='a.as',source_revision=graph['source_revision'])
    print(json.dumps(dict(snapshot=snapshot,graph_view=graph,ast_graph_view=tree,source_view=dict(relative_path='a.as',source_sha256=snapshot['source_sha256'],encoding='utf-8',text=text))))
`],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);const data=JSON.parse(python.stdout);
  const h=await harness();h.select(0);await h.run();await h.complete(0,'a.as',data);
  let real;const loader={mountInteractiveGraphWorkbench(...args){real=shared.mountInteractiveGraphWorkbench(...args);return real;}};
  h.loads[0].resolve(loader);await flush();h.flushFrames();
  assert.equal(h.el('graph-mode').disabled,false);assert.equal(real.viewer.coverage.rendered_nodes,4);
  rowClick(h,0); // outstanding verification from the candidate graph
  h.el('graph-mode').value='syntax';h.el('graph-mode').fire('change');
  h.loads[1].resolve(loader);await flush();h.flushFrames();
  await h.verified(0);assert.equal(h.el('source-excerpt').hidden,true);
  const tree=data.snapshot.provider_artifact.structural_ast;
  assert.equal(real.viewer.coverage.rendered_nodes,tree.nodes.length);
  assert.equal(h.el('node-list').children[0].children[1].children.length,tree.nodes.length);
  const token=tree.nodes.find(n=>n.kind==='token'&&n.name==='X');const index=tree.nodes.indexOf(token);
  rowClick(h,index);await h.verified(1);h.flushFrames();
  assert.equal(real.viewer.selection.id,token.id);assert.equal(h.el('source-excerpt').textContent,'X');
  const block=tree.nodes.find(n=>n.kind==='block_candidate');
  real.viewer.select('node',block.id);await h.verified(2);h.flushFrames();
  assert.equal(row(h,tree.nodes.indexOf(block)).attrs['aria-selected'],'true');
  assert.equal(h.el('source-excerpt').textContent,'BEGIN A$\nMEASURE (X)$\nEND$');
  const edge=data.ast_graph_view.edges.find(e=>e.target===token.id);
  real.viewer.select('edge',edge.id);await h.verified(3);h.flushFrames();
  h.el('edge-endpoints').children[1].fire('click');await h.verified(4);
  assert.equal(h.el('source-excerpt').textContent,'X');
  assert.equal(JSON.parse(h.el('graph-evidence').textContent).record.relationship,'structural_contains');
  h.el('graph-mode').value='candidate';h.el('graph-mode').fire('change');h.loads[2].resolve(loader);await flush();h.flushFrames();
  assert.equal(real.viewer.coverage.rendered_nodes,4);assert.equal(h.el('source-excerpt').hidden,true);
});


test('Python AST mode uses actual shared renderer, exact source positions and no invented spans', {skip:!fs.existsSync(sharedPath)}, async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);
  const {spawnSync}=require('node:child_process');
  const python=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile,runpy
from pathlib import Path
response=runpy.run_path('code_analyzer/web/python_syntax_routes.py')['python_syntax_response']
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    (root/'a.py').write_bytes('é = "😀"; result = é\r\n'.encode('utf-8'))
    print(json.dumps(response('a.py',root)))
`],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);
  const data=JSON.parse(python.stdout);
  const h=await harness();
  h.el('language').value='python';h.el('language').fire('change');await flush();
  assert.equal(h.el('dialect-controls').hidden,true);
  assert.equal(h.el('file-list').children[0].textContent,'a.py');
  h.select(0);await h.run();assert.equal(h.requests[0].url,'/api/python-syntax/analyze');assert.equal(h.requests[0].dialect,undefined);
  await h.complete(0,'a.py',data);
  let real;h.loads[0].resolve({mountInteractiveGraphWorkbench(...args){real=shared.mountInteractiveGraphWorkbench(...args);return real;}});await flush();h.flushFrames();
  assert.equal(h.el('graph-mode').value,'syntax');assert.equal(h.el('graph-mode').disabled,false);
  assert.equal(real.viewer.coverage.rendered_nodes,data.ast_graph_view.nodes.length);
  const nodes=data.snapshot.provider_artifact.structural_ast.nodes;
  const nameIndex=nodes.findIndex(n=>n.kind==='Name'&&n.name==='result');
  rowClick(h,nameIndex);await h.verified(0);h.flushFrames();
  assert.equal(h.verifications[0].url,'/api/python-syntax/verify-source');assert.equal(h.el('source-excerpt').textContent,'result');
  assert.equal(real.viewer.selection.id,nodes[nameIndex].id);
  const operatorIndex=nodes.findIndex(n=>n.span_quality==='context_only');
  rowClick(h,operatorIndex);await h.verified(1);h.flushFrames();
  assert.equal(h.el('source-excerpt').hidden,true);assert.match(h.el('source-status').textContent,/no independent source span/);
  assert.equal(row(h,operatorIndex).children[0].children[0].textContent,'—');
  h.el('language').value='atlas';h.el('language').fire('change');await flush();
  assert.equal(h.el('dialect-controls').hidden,false);assert.equal(h.el('file-list').children[0].textContent,'a.as');
  assert.equal(h.el('graph-host').hidden,true);assert.equal(h.el('source-text').hidden,true);
});

test('switching provider rejects late analysis responses',async()=>{
  const h=await harness();h.select(0);await h.run();
  h.el('language').value='python';h.el('language').fire('change');await flush();h.select(0);await h.run();
  await h.complete(0,'a.as');assert.equal(h.loads.length,0);assert.equal(h.el('source-text').hidden,true);
  assert.equal(h.requests[1].url,'/api/python-syntax/analyze');
});

for (const language of ['atlas','python']) {
  test(`${language} common source sequence uses original IDs, source evidence and real shared renderer`, {skip:!fs.existsSync(sharedPath)}, async()=>{
    const shared=await import(pathToFileURL(sharedPath).href);
    const {spawnSync}=require('node:child_process');
    const python=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile,runpy,sys
from pathlib import Path
from code_analyzer.atlas_graph_presentation import atlas_graph_view
from code_analyzer.syntax_tree_presentation import syntax_analysis_views
from code_analyzer.language_providers.navigation import build_navigation_snapshot
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    if sys.argv[1]=='python':
        (root/'a.py').write_text('def f():\n    x=1\n    return x\ny=2\n')
        response=runpy.run_path('code_analyzer/web/python_syntax_routes.py')['python_syntax_response']
        print(json.dumps(response('a.py',root)))
    else:
        text='BEGIN A$\nMEASURE (X)$\nEND$'
        (root/'a.as').write_text(text)
        snapshot=build_navigation_snapshot('a.as',root,include_provider_artifact=True)
        graph=atlas_graph_view(snapshot)
        views=syntax_analysis_views(snapshot['provider_artifact']['structural_ast'],relative_path='a.as',source_revision=graph['source_revision'])
        print(json.dumps(dict(snapshot=snapshot,graph_view=graph,**views,source_view=dict(relative_path='a.as',source_sha256=snapshot['source_sha256'],encoding='utf-8',text=text))))
`,language],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
    assert.equal(python.status,0,python.stderr);const data=JSON.parse(python.stdout);
    const h=await harness();
    if(language==='python'){h.el('language').value='python';h.el('language').fire('change');await flush();}
    h.select(0);await h.run();await h.complete(0,language==='python'?'a.py':'a.as',data);
    let real;const loader={mountInteractiveGraphWorkbench(...args){real=shared.mountInteractiveGraphWorkbench(...args);return real;}};
    h.loads[0].resolve(loader);await flush();h.flushFrames();
    assert.equal(h.el('graph-mode').disabled,false);
    assert.equal(h.el('mode-candidate').disabled,language==='python');
    const previousRow=row(h,0).children[0].children[0];
    rowClick(h,0); // verification from old lens must not overwrite new lens
    h.el('graph-mode').value='sequence';h.el('graph-mode').fire('change');
    h.loads[1].resolve(loader);await flush();h.flushFrames();
    await h.verified(0);assert.equal(h.el('source-excerpt').hidden,true);
    previousRow.fire('click');assert.equal(h.verifications.length,1);
    const seq=data.source_sequence_view;
    assert.equal(real.viewer.coverage.rendered_nodes,seq.nodes.length);
    assert.equal(h.el('node-list').children[0].children[1].children.length,seq.nodes.length);
    assert.match(h.el('graph-status').textContent,/Statement source order only.*not execution flow/);
    assert.equal(row(h,1).children[1].textContent,'2');
    rowClick(h,1);await h.verified(1);h.flushFrames();
    assert.equal(real.viewer.selection.id,seq.nodes[1].id);
    assert.match(h.el('source-excerpt').textContent,language==='python'?/x=1/:/MEASURE/);
    real.viewer.select('edge',seq.edges[0].id);await h.verified(2);h.flushFrames();
    assert.equal(JSON.parse(h.el('graph-evidence').textContent).record.relationship,'adjacent_statement_in_source');
    h.el('edge-endpoints').children[1].fire('click');await h.verified(3);
    assert.match(h.el('source-excerpt').textContent,language==='python'?/x=1/:/MEASURE/);
    h.el('graph-mode').value='syntax';h.el('graph-mode').fire('change');h.loads[2].resolve(loader);await flush();h.flushFrames();
    assert.equal(real.viewer.coverage.rendered_nodes,data.ast_graph_view.nodes.length);
    assert.equal(h.el('source-excerpt').hidden,true);
  });
}

function scopeResponse(mode, language, paths, fields={}) {
  return {schema:'code-analyzer.source-scope@1',repository:'repo',scope:{mode,language,...fields},
    selection_id:'test-membership-id',content_verified:false,file_count:paths.length,
    files:paths.map(path=>({path,language,provider_id:language}))};
}

test('multi-file scope retains explicit membership across inventory pages and filters',async()=>{
  const h=await harness(url=>{
    const q=new URLSearchParams(url.split('?')[1]);
    const offset=Number(q.get('offset'));
    if(q.get('q'))return {paths:['c.as'],total:1,offset:0,repository:'repo',has_more:false};
    const paths=offset===0?Array.from({length:100},(_,i)=>`file-${i}.as`):['c.as'];
    return {paths,total:101,offset,repository:'repo',has_more:offset===0};
  });
  h.el('scope-mode').value='multiple';h.el('scope-mode').fire('change');await flush();
  h.select(0);h.select(99);assert.equal(h.el('analyze').disabled,true);
  h.el('next').fire('click');await flush();h.select(0);
  h.el('filter').value='c';h.el('refresh').fire('click');await flush();
  assert.equal(h.el('file-list').children[0].attrs['aria-selected'],'true');
  h.el('scope-preview').fire('click');await flush();
  assert.equal(h.requests[0].url,'/api/source-scope/resolve');
  assert.equal(h.requests[0].mode,'multiple');
  assert.deepEqual(h.requests[0].paths,['file-0.as','file-99.as','c.as']);
  h.requests[0].resolve(response(scopeResponse('multiple','atlas',['c.as','file-0.as','file-99.as'],{paths:['c.as','file-0.as','file-99.as']})));await flush();
  assert.equal(h.el('scope-members').value,'c.as\nfile-0.as\nfile-99.as');
  assert.match(h.el('scope-status').textContent,/3 eligible files/);
  await h.run();assert.equal(h.requests.length,1); // no misleading single-file analysis
  h.el('scope-clear').fire('click');assert.equal(h.el('scope-preview').disabled,true);
  assert.equal(h.el('scope-members').hidden,true);
  h.el('scope-mode').value='single';h.el('scope-mode').fire('change');await flush();
  h.select(0);await h.run();assert.equal(h.requests[1].path,'c.as');
});

test('directory scope is explicit and stale results cannot cross scope or language changes',async()=>{
  const h=await harness();h.el('scope-mode').value='recursive';h.el('scope-mode').fire('change');await flush();
  h.el('scope-directory').value='programs';h.el('scope-directory').fire('input');
  h.el('scope-preview').fire('click');await flush();
  assert.equal(h.requests[0].directory,'programs');assert.equal(h.requests[0].language,'atlas');
  h.el('scope-directory').value='tests';h.el('scope-directory').fire('input');
  h.el('scope-preview').fire('click');await flush();
  h.requests[0].resolve(response(scopeResponse('recursive','atlas',['programs/a.as'],{directory:'programs'})));await flush();
  assert.equal(h.el('scope-members').hidden,true);
  h.requests[1].resolve(response(scopeResponse('recursive','atlas',['tests/a.as','tests/sub/b.as'],{directory:'tests'})));await flush();
  assert.equal(h.el('scope-members').value,'tests/a.as\ntests/sub/b.as');
  h.el('scope-preview').fire('click');await flush();
  h.el('language').value='python';h.el('language').fire('change');await flush();
  h.requests[2].resolve(response(scopeResponse('recursive','atlas',['tests/a.as'],{directory:'tests'})));await flush();
  assert.equal(h.el('scope-members').hidden,true);
  h.el('scope-mode').value='repository';h.el('scope-mode').fire('change');await flush();
  h.el('scope-preview').fire('click');await flush();assert.equal(h.requests[3].language,'python');assert.equal(h.requests[3].mode,'repository');
  h.requests[3].resolve(response(scopeResponse('repository','python',['a.py','nested/b.py'])));await flush();
  assert.equal(h.el('scope-members').value,'a.py\nnested/b.py');
});

test('mismatched membership or provider response is rejected instead of displaying partial selection',async()=>{
  const h=await harness();h.el('scope-mode').value='multiple';h.el('scope-mode').fire('change');await flush();
  h.select(0);h.select(1);h.el('scope-preview').fire('click');await flush();
  h.requests[0].resolve(response(scopeResponse('multiple','atlas',['a.as'],{paths:['a.as']})));await flush();
  assert.equal(h.el('scope-members').hidden,true);assert.match(h.el('scope-status').textContent,/mismatched/);
  h.el('scope-preview').fire('click');await flush();
  h.requests[1].resolve(response(scopeResponse('multiple','python',['a.as','b.as'],{paths:['a.as','b.as']})));await flush();
  assert.equal(h.el('scope-members').hidden,true);assert.match(h.el('scope-status').textContent,/mismatched/);
});

test('reviewed group parses all selected files and inspects retained results without another parse',async()=>{
  const h=await harness();
  h.el('scope-mode').value='multiple';h.el('scope-mode').fire('change');await flush();
  h.select(0);h.select(1);h.el('scope-preview').fire('click');await flush();
  const manifest=scopeResponse('multiple','atlas',['a.as','b.as'],{paths:['a.as','b.as']});
  h.requests[0].resolve(response(manifest));await flush();
  assert.equal(h.el('group-analyze').disabled,false);
  h.el('group-analyze').fire('click');await flush();
  assert.equal(h.requests[1].url,'/api/source-scope/analyze');
  assert.equal(h.requests[1].selection_id,manifest.selection_id);
  assert.equal(h.requests[1].dialect.profile,'dollar');
  const files=['a.as','b.as'].map(path=>({path,language:'atlas',provider_id:'atlas',status:'analyzed',source_sha256:path+'-digest',analysis:fixture(path)}));
  h.requests[1].resolve(response({schema:'code-analyzer.group-analysis@1',manifest,files,counts:{analyzed:2,failed:0,stale:0},complete:true,membership_current:true,source_index:{state:'indexed'},graphs:{ast_graph_view:{graph_view:{nodes:[],edges:[]}}}}));await flush();
  assert.match(h.el('group-status').textContent,/2 analyzed/);
  assert.match(h.el('group-status').textContent,/Provider evidence indexed locally/);
  assert.equal(h.el('group-files').children.length,2);
  h.el('group-files').children[0].fire('click');h.loads[0].resolve(h.api);await flush();
  rowClick(h,0);assert.equal(h.verifications[0].path,'a.as');
  h.el('group-files').children[1].fire('click');h.loads[1].resolve(h.api);await flush();
  await h.verified(0);assert.equal(h.el('source-excerpt').hidden,true);
  rowClick(h,0);assert.equal(h.verifications[1].path,'b.as');
  await h.verified(1);assert.equal(h.requests.length,2);
  assert.equal(h.el('group-analyze').disabled,false);
  h.el('dialect-profile').fire('change');await flush();
  assert.equal(h.el('group-results').hidden,true);assert.equal(h.el('graph-host').hidden,true);
  assert.equal(h.el('group-analyze').disabled,true);
});

test('group failures are explicit and stale results cannot cross scope changes',async()=>{
  const h=await harness();h.el('scope-mode').value='repository';h.el('scope-mode').fire('change');await flush();
  const manifest=scopeResponse('repository','atlas',['a.as','b.as']);
  h.el('scope-preview').fire('click');await flush();h.requests[0].resolve(response(manifest));await flush();
  h.el('group-analyze').fire('click');await flush();
  const failed={schema:'code-analyzer.group-analysis@1',manifest,files:[{path:'a.as',language:'atlas',provider_id:'atlas',status:'failed',error:'unavailable'},{path:'b.as',language:'atlas',provider_id:'atlas',status:'stale',error:'changed'}],counts:{analyzed:0,failed:1,stale:1},complete:false,membership_current:false,source_index:{state:'failed',error:'index unavailable'},graphs:{}};
  h.requests[1].resolve(response(failed));await flush();
  assert.match(h.el('group-status').textContent,/1 failed · 1 stale/);assert.match(h.el('group-status').textContent,/membership changed/);assert.match(h.el('group-status').textContent,/Source index failed: index unavailable/);
  assert.ok(h.el('group-files').children.every(b=>b.disabled));
  h.el('group-analyze').fire('click');await flush();
  h.el('language').value='python';h.el('language').fire('change');await flush();
  h.requests[2].resolve(response(failed));await flush();assert.equal(h.el('group-results').hidden,true);
  assert.equal(h.el('group-analyze').disabled,true);
});

test('combined provider graphs validate with the actual shared graph contract', {skip:!fs.existsSync(sharedPath)},async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);
  const {spawnSync}=require('node:child_process');
  const python=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile
from pathlib import Path
from code_analyzer.group_analysis import analyze_source_group
from code_analyzer.language_providers.inventory import resolve_source_scope
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    for p in ('one.as','two.as'): (root/p).write_text('BEGIN$\nMEASURE X$\nEND$')
    for p in ('one.py','two.py'): (root/p).write_text('def f():\n    return 1\n')
    groups=[]
    for lang in ('atlas','python'):
        manifest=resolve_source_scope(root,{'mode':'repository','language':lang})
        result=analyze_source_group(root,{'scope':manifest['scope'],'selection_id':manifest['selection_id']})
        groups.extend(v['graph_view'] for v in result['graphs'].values())
    print(json.dumps(groups))
`],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);const views=JSON.parse(python.stdout);assert.equal(views.length,6);
  for(const view of views){const validated=shared.validateInteractiveGraphView(view);assert.equal(validated.nodes.length,view.nodes.length);assert.equal(validated.edges.length,view.edges.length);assert.ok(validated.edges.every(e=>!e.traceable));}
});

test('symbol rule selection is explicit, invalidates old analysis and exposes candidate scope evidence',async()=>{
  const h=await harness(); h.select(0); await h.run();
  assert.equal(h.requests[0].dialect.symbols,undefined);
  h.el('symbol-profile').value='illustrative';h.el('symbol-profile').fire('change');
  await h.complete(0,'a.as');assert.equal(h.loads.length,0);
  h.el('dialect-options').value='{"symbols":{"scope_policy":"nearest_candidate"}}';h.el('dialect-options').fire('input');
  await h.run(); assert.deepEqual(h.requests[1].dialect.symbols,{profile:'illustrative',scope_policy:'nearest_candidate'});
  const data=fixture('a.as');const artifact=data.snapshot.provider_artifact;
  artifact.graph.nodes[1].kind='reference_candidate';data.snapshot.items[1].kind='reference_candidate';
  artifact.references=[{reference_id:'op-1',scope_id:'block-1',kind_hint:'procedure',resolution:'unresolved',resolution_basis:'nearest_structural_candidate_scope'}];
  artifact.scopes=[{id:'block-1',parent_id:'file-scope',status:'paired'}];
  await h.complete(1,'a.as',data);h.loads[0].resolve(h.api);await flush();
  h.mounts[0].options.onSelect(event(h.mounts[0],'node','op-1'));
  const detail=JSON.parse(h.el('graph-evidence').textContent);
  assert.equal(detail.candidate_detail.resolution,'unresolved');assert.equal(detail.scope.parent_id,'file-scope');
  h.el('symbol-profile').value='custom';h.el('symbol-profile').fire('change');assert.equal(h.mounts[0].destroyed,true);
  await h.run();assert.deepEqual(h.requests[2].dialect.symbols,{scope_policy:'nearest_candidate'});
});

test('group candidate summary and evidence are explicit and cleared on scope change',async()=>{
  const h=await harness();h.el('scope-mode').value='repository';h.el('scope-mode').fire('change');await flush();
  const manifest=scopeResponse('repository','atlas',['a.as','b.as']);
  h.el('scope-preview').fire('click');await flush();h.requests[0].resolve(response(manifest));await flush();
  h.el('group-analyze').fire('click');await flush();
  const files=['a.as','b.as'].map(path=>({path,language:'atlas',provider_id:'atlas',status:'analyzed',source_sha256:path+'-digest',analysis:fixture(path)}));
  const cross={coverage:'complete',summary:{unique_candidate:1,ambiguous:0,unresolved:1,partial_candidates:0,partial_unresolved:0,candidate_edge_count:1,file_dependency_count:1},references:[{reference:{name:'<script>'},status:'unresolved'}]};
  h.requests[1].resolve(response({schema:'code-analyzer.group-analysis@1',manifest,files,counts:{analyzed:2,failed:0,stale:0},complete:true,membership_current:true,cross_file_candidates:cross,graphs:{}}));await flush();
  assert.match(h.el('group-status').textContent,/1 unique, 0 ambiguous, 1 unresolved/);
  assert.match(h.el('group-status').textContent,/No verified dependency or execution claims/);
  assert.equal(h.el('group-candidates').hidden,false);
  assert.equal(h.el('group-candidate-evidence').textContent,'');
  h.el('group-candidates').open=true;h.el('group-candidates').fire('toggle');
  assert.deepEqual(JSON.parse(h.el('group-candidate-evidence').textContent),cross);
  h.el('scope-mode').value='single';h.el('scope-mode').fire('change');await flush();
  assert.equal(h.el('group-candidates').hidden,true);assert.equal(h.el('group-candidate-evidence').textContent,'');
});

test('cross-file candidate edges validate in actual shared graph contract', {skip:!fs.existsSync(sharedPath)},async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);
  const {spawnSync}=require('node:child_process');
  const python=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile
from pathlib import Path
from code_analyzer.group_analysis import analyze_source_group
from code_analyzer.language_providers.inventory import resolve_source_scope
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    (root/'one.as').write_text('CALL A$')
    for p in ('two.as','three.as'): (root/p).write_text('PROCEDURE A$')
    manifest=resolve_source_scope(root,{'mode':'repository','language':'atlas'})
    result=analyze_source_group(root,{'scope':manifest['scope'],'selection_id':manifest['selection_id'],'dialect':{'symbols':{'profile':'illustrative'}}})
    print(json.dumps(result['graphs']['graph_view']['graph_view']))
`],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);
  const view=JSON.parse(python.stdout);const validated=shared.validateInteractiveGraphView(view);
  const edges=validated.edges.filter(e=>e.kind==='candidate_cross_file_reference');
  assert.equal(edges.length,2);assert.ok(edges.every(e=>!e.traceable));
  assert.equal(validated.edges.length,view.display.coverage.total_edges);
});

// GS-14 exercises the complete backend group result with the existing DOM harness.
function systemFixture(lang='atlas') {
  const {spawnSync}=require('node:child_process');
  const python=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile,sys
from pathlib import Path
from code_analyzer.group_analysis import analyze_source_group
from code_analyzer.language_providers.inventory import resolve_source_scope
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder); lang=sys.argv[1]
    if lang=='atlas':
        (root/'a.as').write_text('CALL A$CALL A$')
        (root/'b.as').write_text('PROCEDURE A$')
        (root/'c.as').write_text('PROCEDURE A$')
        settings={'dialect':{'symbols':{'profile':'illustrative'}}}
    else:
        (root/'a.py').write_text('x = 1\n')
        (root/'b.py').write_text('y = 2\n')
        settings={}
    manifest=resolve_source_scope(root,{'mode':'repository','language':lang})
    result=analyze_source_group(root,{'scope':manifest['scope'],'selection_id':manifest['selection_id'],**settings})
    print(json.dumps(result))
`,lang],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);
  return JSON.parse(python.stdout);
}
async function loadSystem(h,data){
  if(data.manifest.scope.language==='python'){
    h.el('language').value='python';h.el('language').fire('change');await flush();
  }
  h.el('scope-mode').value='repository';h.el('scope-mode').fire('change');await flush();
  h.el('scope-preview').fire('click');await flush();h.requests[0].resolve(response(data.manifest));await flush();
  h.el('group-analyze').fire('click');await flush();h.requests[1].resolve(response(data));await flush();
}
const graphEvent=(view,kind,id)=>({view_id:view.view_id,source_revision:view.source_revision,graph_role:view.graph_role,kind,id});

test('system overview and detailed group views navigate both cross-file endpoints using retained evidence', {skip:!fs.existsSync(sharedPath)},async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);
  const data=systemFixture();const h=await harness();await loadSystem(h,data);
  const actual=[];const loader={mountInteractiveGraphWorkbench(...args){const real=shared.mountInteractiveGraphWorkbench(...args);actual.push(real);return real;}};
  h.loads[0].resolve(loader);await flush();h.flushFrames();
  const overview=data.system_graph.graph_view;
  assert.equal(actual[0].viewer.coverage.rendered_nodes,3);assert.equal(overview.edges.length,2);
  actual[0].viewer.select('edge',overview.edges[0].id);h.flushFrames();
  assert.equal(h.el('system-candidate-list').children.length,2);
  const first=h.el('system-candidate-list').children[0];
  first.children[1].fire('click');await flush();assert.equal(h.verifications[0].path,'a.as');
  h.loads[1].resolve(loader);await h.verified(0);h.flushFrames();
  assert.equal(h.el('source-excerpt').textContent,'A');
  const pair=JSON.parse(h.el('system-evidence').textContent).mapping.file_pair;
  first.children[2].fire('click');await flush();assert.equal(h.verifications[1].path,pair.target_path);
  h.loads[2].resolve(loader);await h.verified(1);h.flushFrames();assert.equal(h.el('source-excerpt').textContent,'A');
  assert.equal(h.requests.length,2); // no additional parsing
  h.el('system-mode').value='graph_view';h.el('system-mode').fire('change');await flush();
  assert.equal(h.el('source-excerpt').hidden,true);
  h.loads[3].resolve(loader);await flush();h.flushFrames();
  const graph=data.graphs.graph_view.graph_view;const edge=graph.edges.find(e=>e.kind==='candidate_cross_file_reference');
  actual[3].viewer.select('edge',edge.id);h.flushFrames();
  const cross=JSON.parse(h.el('system-evidence').textContent).mapping.cross_file_record;
  assert.equal(cross.status,'ambiguous');assert.equal(h.el('system-actions').children.length,2);
  h.el('system-actions').children[1].fire('click');await flush();
  h.loads[4].resolve(loader);await h.verified(2);h.flushFrames();
  assert.equal(h.el('source-excerpt').textContent,'A');assert.equal(h.verifications[2].path,cross.target.path);
  actual[3].viewer.select('node',edge.source);await flush();
  h.loads[5].resolve(loader);await h.verified(3);h.flushFrames();
  assert.equal(h.verifications[3].path,'a.as');assert.equal(h.el('source-excerpt').textContent,'A');
  assert.equal(h.el('group-files').children[0].attrs['aria-current'],'true');
});

test('Python group hierarchy and sequence select the matching original lens without reparsing',async()=>{
  const data=systemFixture('python');const h=await harness();await loadSystem(h,data);
  h.loads[0].resolve(h.api);await flush();
  for(const [i,lens,mode] of [[0,'ast_graph_view','syntax'],[1,'source_sequence_view','sequence']]){
    h.el('system-mode').value=lens;h.el('system-mode').fire('change');await flush();
    h.loads[1+i*2].resolve(h.api);await flush();
    const entry=data.graphs[lens];const record=entry.evidence.find(e=>e.kind==='node'&&e.source_id===data.files[1].source_id&&
      data.files[1].analysis[lens].nodes.find(n=>n.id===e.local_id)?.label.includes('Assign'));
    assert.ok(record);const groupMount=h.mounts[h.mounts.length-1];
    groupMount.options.onSelect(graphEvent(entry.graph_view,'node',record.id));await flush();
    h.loads[2+i*2].resolve(h.api);await h.verified(i);
    assert.equal(h.el('graph-mode').value,mode);assert.equal(h.verifications[i].path,'b.py');
    assert.equal(h.el('source-excerpt').textContent,'y = 2');
    assert.equal(h.mounts[h.mounts.length-1].selections[0].id,record.local_id);
  }
  assert.equal(h.requests.length,2);
});

test('system viewer failure keeps paged evidence navigation and stale source verification fails closed',async()=>{
  const data=systemFixture();const h=await harness();await loadSystem(h,data);
  h.loads[0].reject(new Error('missing renderer'));await flush();
  assert.match(h.el('system-status').textContent,/viewer unavailable/);assert.equal(h.el('system-retry').hidden,false);
  h.el('system-filter').value='b.as';h.el('system-filter').fire('input');
  const button=h.el('system-records').children.find(b=>b.textContent.includes('source_file'));
  button.fire('click');await flush();assert.equal(h.verifications[0].path,'b.as');
  h.loads[1].reject(new Error('missing renderer'));h.verifications[0].resolve({ok:false,json:async()=>({error:'changed'})});await flush();
  assert.equal(h.el('source-text').hidden,true);assert.match(h.el('source-status').textContent,/historical/);
  h.el('system-retry').fire('click');await flush();
  h.el('scope-mode').value='single';h.el('scope-mode').fire('change');await flush();
  h.loads[2].resolve(h.api);await flush();
  assert.equal(h.el('system-panel').hidden,true);assert.equal(h.mounts.length,0);
  button.fire('click');assert.equal(h.verifications.length,1);
});

test('late group graph callbacks and old endpoint buttons cannot cross group lens changes',async()=>{
  const data=systemFixture();const h=await harness();await loadSystem(h,data);
  h.loads[0].resolve(h.api);await flush();
  const old=h.mounts[0],view=data.system_graph.graph_view;
  old.options.onSelect(graphEvent(view,'edge',view.edges[0].id));
  const stale=h.el('system-candidate-list').children[0].children[1];
  h.el('system-mode').value='ast_graph_view';h.el('system-mode').fire('change');await flush();
  assert.equal(old.destroyed,true);stale.fire('click');old.options.onSelect(graphEvent(view,'node',view.nodes[0].id));
  assert.equal(h.verifications.length,0);
  h.loads[1].resolve(h.api);await flush();
  const current=h.mounts[1],currentView=data.graphs.ast_graph_view.graph_view;
  current.options.onSelect({...graphEvent(currentView,'node',currentView.nodes[0].id),source_revision:'old'});
  assert.equal(h.verifications.length,0);
  current.options.onSelect(graphEvent(currentView,'node',currentView.nodes[0].id));await flush();
  assert.equal(h.verifications.length,1);
  h.el('scope-mode').value='single';h.el('scope-mode').fire('change');await flush();
  h.loads[2].resolve(h.api);await h.verified(0);
  assert.equal(h.el('source-text').hidden,true);assert.equal(h.el('system-panel').hidden,true);
});

test('partial file overview exposes unavailable member evidence but cannot navigate it',async()=>{
  const data=systemFixture();const unavailable=data.files[1];unavailable.status='stale';unavailable.error='changed';
  data.counts={analyzed:2,failed:0,stale:1};data.complete=false;
  // Synthetic presentation-only fixture, not a sealed backend result.
  delete data.analysis_snapshot;
  // A projection with an explicitly stale node and no candidate edges.
  data.system_graph.graph_view.edges=[];
  data.system_graph.graph_view.display.coverage.total_edges=0;
  data.system_graph.evidence=data.system_graph.evidence.filter(e=>e.kind==='file');
  data.system_graph.graph_view.nodes.find(n=>n.label===unavailable.path).group='stale';
  const h=await harness();await loadSystem(h,data);h.loads[0].resolve(h.api);await flush();
  const view=data.system_graph.graph_view;const node=view.nodes.find(n=>n.label===unavailable.path);
  h.mounts[0].options.onSelect(graphEvent(view,'node',node.id));await flush();
  const evidence=JSON.parse(h.el('system-evidence').textContent);
  assert.equal(evidence.file.status,'stale');assert.equal(evidence.complete,false);
  assert.equal(h.el('system-actions').children.length,0);assert.equal(h.verifications.length,0);
  assert.equal(h.el('source-text').hidden,true);assert.match(h.el('system-status').textContent,/partial analysis/);
});

test('group record browser exposes records beyond its first presentation page',async()=>{
  const data=systemFixture();const entry=data.system_graph;
  // Additional reviewed files and matching file evidence, no invented relationships.
  const base=data.files[0];
  for(let i=0;i<101;i++){
    const path=`extra-${i}.as`,sid=`extra-${i}`;
    data.manifest.files.push({path,language:base.language,provider_id:base.provider_id});
    data.files.push({path,language:base.language,provider_id:base.provider_id,source_id:sid,status:'failed',error:'unavailable'});
    entry.graph_view.nodes.push({id:sid,label:path,kind:'source_file',group:'failed',position:{x:0,y:i*100}});
    entry.evidence.push({id:sid,kind:'file',source_id:sid,local_id:null});
  }
  data.manifest.file_count=data.files.length;data.counts.failed=101;data.complete=false;
  // Synthetic presentation-only fixture, not a sealed backend result.
  delete data.analysis_snapshot;
  entry.graph_view.display.coverage.total_nodes=entry.graph_view.nodes.length;
  const h=await harness();await loadSystem(h,data);h.loads[0].reject(new Error('not mounted'));await flush();
  assert.equal(h.el('system-records').children.length,100);
  assert.equal(h.el('system-next').disabled,false);h.el('system-next').fire('click');
  assert.equal(h.el('system-records').children.length,6);assert.equal(h.el('system-next').disabled,true);
  h.el('system-filter').value='extra-100.as';h.el('system-filter').fire('input');
  assert.equal(h.el('system-records').children.length,1);
  h.el('system-records').children[0].fire('click');
  assert.equal(JSON.parse(h.el('system-evidence').textContent).file.path,'extra-100.as');
});

// GS-15 uses a deliberately supplied test-only CFG, never inferred from AST order.
function controlFixture(group=false) {
  const {spawnSync}=require('node:child_process');
  const run=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile,sys,runpy
from pathlib import Path
from code_analyzer.source_analysis import python_syntax_response
from code_analyzer.control_flow import attach_control_flow
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer import group_analysis
fixture=runpy.run_path('tests/test_uca_gs15_control_flow_contract.py')['example_flow']
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder); (root/'a.py').write_text('while flag:\n    x = 1\n')
    def producer(path,root):
        data=python_syntax_response(path,root,include_control_flow=False)
        return attach_control_flow(data,fixture(data))
    if sys.argv[1]=='group':
        (root/'b.py').write_text('y = 2\n')
        group_analysis.python_syntax_response=lambda p,r:producer(p,r) if p=='a.py' else python_syntax_response(p,r,include_control_flow=False)
        manifest=resolve_source_scope(root,{'mode':'repository','language':'python'})
        data=group_analysis.analyze_source_group(root,{'scope':manifest['scope'],'selection_id':manifest['selection_id']})
    else: data=producer('a.py',root)
    print(json.dumps(data))
`,group?'group':'single'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(run.status,0,run.stderr);return JSON.parse(run.stdout);
}

test('control flow is capability-gated and uses original syntax evidence with the real renderer', {skip:!fs.existsSync(sharedPath)},async()=>{
  const shared=await import(pathToFileURL(sharedPath).href), data=controlFixture();
  const h=await harness();assert.equal(h.el('mode-control').disabled,true);
  h.el('language').value='python';h.el('language').fire('change');await flush();
  h.select(0);await h.run();await h.complete(0,'a.py',data);
  assert.equal(h.el('mode-control').disabled,false);
  h.loads[0].resolve(h.api);await flush();
  h.el('graph-mode').value='control';h.el('graph-mode').fire('change');await flush();
  let real;h.loads[1].resolve({mountInteractiveGraphWorkbench(...args){real=shared.mountInteractiveGraphWorkbench(...args);return real;}});await flush();h.flushFrames();
  assert.equal(real.viewer.coverage.rendered_nodes,4);
  assert.match(h.el('graph-status').textContent,/Not observed execution/);
  real.viewer.select('node','body');await h.verified(0);h.flushFrames();
  assert.equal(h.el('source-excerpt').textContent,'x = 1');
  assert.equal(JSON.parse(h.el('graph-evidence').textContent).syntax_anchor.kind,'Assign');
  real.viewer.select('edge','e2');await h.verified(1);h.flushFrames();
  assert.equal(JSON.parse(h.el('graph-evidence').textContent).record.kind,'true');
  h.el('edge-endpoints').children[1].fire('click');await h.verified(2);
  assert.equal(h.el('source-excerpt').textContent,'x = 1');
  real.viewer.select('node','entry');await h.verified(3);h.flushFrames();
  assert.equal(h.el('source-excerpt').hidden,true);
  h.select(1);assert.equal(h.el('mode-control').disabled,true);
});

test('combined control flow navigates retained records and reports missing file models',async()=>{
  const data=controlFixture(true),h=await harness();await loadSystem(h,data);
  h.loads[0].resolve(h.api);await flush();
  h.el('system-mode').value='control_flow_view';h.el('system-mode').fire('change');await flush();
  h.loads[1].resolve(h.api);await flush();
  assert.match(h.el('system-status').textContent,/1 of 2 files/);
  const view=data.graphs.control_flow_view.graph_view;
  const node=view.nodes.find(n=>n.label==='Body');
  h.mounts[1].options.onSelect(graphEvent(view,'node',node.id));await flush();
  h.loads[2].resolve(h.api);await h.verified(0);await flush();
  assert.equal(h.el('graph-mode').value,'control');
  assert.equal(h.el('source-excerpt').textContent,'x = 1');
  assert.equal(h.requests.length,2);
});

test('mismatched control flow revision is rejected before graph presentation',async()=>{
  const data=controlFixture();data.control_flow_view.source_revision='wrong';
  const h=await harness();h.el('language').value='python';h.el('language').fire('change');await flush();
  h.select(0);await h.run();await h.complete(0,'a.py',data);
  assert.equal(h.loads.length,0);assert.equal(h.el('source-text').hidden,true);
  assert.match(h.el('analysis-status').textContent,/Control flow artifact does not match/);
});

test('native Python producer activates control flow and locates actual branch evidence', {skip:!fs.existsSync(sharedPath)}, async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);
  const {spawnSync}=require('node:child_process');
  const run=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile
from pathlib import Path
from code_analyzer.source_analysis import python_syntax_response
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder); (root/'a.py').write_text('def f(flag):\n    if flag:\n        return 1\n    return 2\n')
    print(json.dumps(python_syntax_response('a.py',root)))
`],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(run.status,0,run.stderr);
  const data=JSON.parse(run.stdout), flow=data.snapshot.provider_artifact.control_flow;
  const h=await harness();h.el('language').value='python';h.el('language').fire('change');await flush();
  h.select(0);await h.run();await h.complete(0,'a.py',data);
  assert.equal(h.el('mode-control').disabled,false);
  h.loads[0].resolve(h.api);await flush();
  h.el('graph-mode').value='control';h.el('graph-mode').fire('change');await flush();
  let real;h.loads[1].resolve({mountInteractiveGraphWorkbench(...args){real=shared.mountInteractiveGraphWorkbench(...args);return real;}});await flush();h.flushFrames();
  assert.equal(real.viewer.coverage.rendered_nodes,flow.nodes.length);
  assert.match(h.el('graph-status').textContent,/partial/);
  assert.match(h.el('graph-status').textContent,/Implicit exceptions/);
  const branch=flow.edges.find(e=>e.kind==='true');
  real.viewer.select('edge',branch.id);await h.verified(0);h.flushFrames();
  assert.equal(JSON.parse(h.el('graph-evidence').textContent).record.kind,'true');
  h.el('edge-endpoints').children[1].fire('click');await h.verified(1);h.flushFrames();
  assert.equal(h.el('source-excerpt').textContent,'return 1');
  const record=JSON.parse(h.el('graph-evidence').textContent);
  assert.equal(record.target.syntax_anchor.kind,'Return');
});

test('opt-in ATLAS producer exposes candidate coverage and locates branch evidence', {skip:!fs.existsSync(sharedPath)}, async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);
  const {spawnSync}=require('node:child_process');
  const run=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile,runpy
from pathlib import Path
from code_analyzer.source_analysis import atlas_syntax_response
from code_analyzer.language_providers._atlas_engine.dialect import analysis_config_from_dialect
rules=runpy.run_path('tests/test_uca_gs17_atlas_control_flow.py')['DIALECT']
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder); (root/'a.as').write_text('IF X$APPLY A$ELSE$APPLY B$END IF$')
    print(json.dumps(atlas_syntax_response('a.as',root,analysis_config_from_dialect(rules))))
`],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(run.status,0,run.stderr);
  const data=JSON.parse(run.stdout),flow=data.snapshot.provider_artifact.control_flow;
  const h=await harness();assert.equal(h.el('mode-control').disabled,true);
  h.el('dialect-options').value=JSON.stringify({control_flow:{statements:[{head:'APPLY',role:'fallthrough'}]}});
  h.select(0);await h.run();assert.ok(h.requests[0].dialect.control_flow);
  await h.complete(0,'a.as',data);assert.equal(h.el('mode-control').disabled,false);
  assert.match(h.el('coverage').textContent,/no verified ATLAS grammar/i);
  h.loads[0].resolve(h.api);await flush();
  h.el('graph-mode').value='control';h.el('graph-mode').fire('change');await flush();
  let real;h.loads[1].resolve({mountInteractiveGraphWorkbench(...args){real=shared.mountInteractiveGraphWorkbench(...args);return real;}});await flush();h.flushFrames();
  assert.equal(real.viewer.coverage.rendered_nodes,flow.nodes.length);
  const branch=flow.edges.find(e=>e.kind==='true');real.viewer.select('edge',branch.id);await h.verified(0);h.flushFrames();
  assert.equal(JSON.parse(h.el('graph-evidence').textContent).record.certainty,'candidate');
  h.el('edge-endpoints').children[1].fire('click');await h.verified(1);h.flushFrames();
  assert.equal(h.el('source-excerpt').textContent,'APPLY A$');
});

test('common relationship evidence pages are revision-scoped and clear with group scope', async()=>{
  const data=systemFixture('atlas');const h=await harness();
  const evidence=data.relationship_evidence;
  assert.ok(evidence.records.length>0);
  const seed=evidence.records[0];
  evidence.records=Array.from({length:205},(_,i)=>({...seed,id:`test-${i}`}));
  evidence.summary.record_count=205;
  await loadSystem(h,data);
  assert.equal(h.el('group-relationships').hidden,false);
  h.el('group-relationships').open=true;h.el('group-relationships').fire('toggle');
  assert.equal(JSON.parse(h.el('group-relationship-evidence').textContent).length,100);
  h.el('group-relationship-next').fire('click');h.el('group-relationship-next').fire('click');
  assert.equal(JSON.parse(h.el('group-relationship-evidence').textContent).length,5);
  assert.equal(h.el('group-relationship-next').disabled,true);
  h.el('scope-mode').value='single';h.el('scope-mode').fire('change');await flush();
  assert.equal(h.el('group-relationships').hidden,true);
  assert.equal(h.el('group-relationship-evidence').textContent,'');
});

test('relationship filters and indexed traversal retain original endpoint evidence', async()=>{
  const data=systemFixture('atlas'), h=await harness();await loadSystem(h,data);
  h.loads[0].resolve(h.api);await flush();
  h.el('group-relationships').open=true;h.el('group-relationships').fire('toggle');
  h.el('rel-kind').value='call';h.el('rel-kind').fire('change');
  h.el('rel-target-path').value='b.as';h.el('rel-target-path').fire('input');
  const records=JSON.parse(h.el('group-relationship-evidence').textContent);
  assert.equal(records.length,2);assert.ok(records.every(r=>r.targets.length===2));
  const source=records[0].source,target=records[0].targets.find(t=>t.path==='b.as');
  h.el('rel-seed').value='a.as';h.el('rel-direction').value='outgoing';h.el('rel-depth').value='1';
  h.el('rel-run').fire('click');await flush();
  const req=h.requests[2];assert.equal(req.url,'/api/source-index/group-query');
  assert.equal(req.revision,data.analysis_revision);assert.equal(req.kind,'call');assert.equal(req.depth,1);
  assert.equal(req.seed,'a.as');assert.equal(req.target_path,undefined);
  const payload={schema:'code-analyzer.relationship-traversal@1',analysis_revision:data.analysis_revision,
    status:{revision:data.analysis_revision,state:'current'},scope_coverage:'complete',operation:'neighborhood',level:'file',
    offset:0,limit:100,total:101,reached_node_count:3,limitations:['Evidence only.'],items:[{source,target}]};
  req.resolve(response(payload));await flush();
  assert.match(h.el('rel-result-status').textContent,/current index.*3 reached/);
  const buttons=h.el('rel-result-links').children[0].children;assert.equal(buttons.length,2);
  buttons[1].fire('click');await flush();assert.equal(h.verifications[0].path,'b.as');
  h.loads[1].resolve(h.api);await h.verified(0);assert.equal(h.el('source-excerpt').textContent,'A');
  h.el('rel-next').fire('click');await flush();assert.equal(h.requests[3].offset,100);
  // A filter change invalidates a pending page and any old source actions.
  h.el('rel-status').value='unique_candidate';h.el('rel-status').fire('input');
  h.requests[3].resolve(response({...payload,offset:100}));await flush();
  assert.equal(h.el('rel-result').textContent,'');buttons[1].fire('click');assert.equal(h.verifications.length,1);
  assert.equal(JSON.parse(h.el('group-relationship-evidence').textContent).length,0);
});

test('traversal historical access is explicit and stale group responses are discarded',async()=>{
  const data=systemFixture('atlas'),h=await harness();await loadSystem(h,data);
  h.el('rel-seed').value='a.as';h.el('rel-run').fire('click');await flush();
  assert.equal(h.requests[2].allow_historical,false);
  h.requests[2].resolve({ok:false,json:async()=>({error:'Group index is stale'})});await flush();
  assert.match(h.el('rel-result-status').textContent,/stale/);
  h.el('rel-historical').checked=true;h.el('rel-historical').fire('change');h.el('rel-run').fire('click');await flush();
  assert.equal(h.requests[3].allow_historical,true);
  const record=data.relationship_evidence.records.find(r=>r.kind==='call'&&r.targets.length);
  const payload={schema:'code-analyzer.relationship-traversal@1',analysis_revision:data.analysis_revision,
    status:{revision:data.analysis_revision,state:'stale'},scope_coverage:'complete',operation:'neighborhood',level:'file',
    offset:0,limit:100,total:1,reached_node_count:2,limitations:[],items:[{source:record.source,target:record.targets[0]}]};
  h.requests[3].resolve(response(payload));await flush();
  assert.equal(h.el('rel-result-links').children.length,0);assert.match(h.el('rel-result-status').textContent,/stale index/);
  h.el('rel-run').fire('click');await flush();h.el('scope-mode').value='single';h.el('scope-mode').fire('change');await flush();
  h.requests[4].resolve(response(payload));await flush();assert.equal(h.el('rel-result').textContent,'');
});


test('group snapshot identity and persistence status cannot disagree',async()=>{
  const h=await harness();h.el('scope-mode').value='repository';h.el('scope-mode').fire('change');await flush();
  const manifest=scopeResponse('repository','atlas',['a.as']);
  h.el('scope-preview').fire('click');await flush();h.requests[0].resolve(response(manifest));await flush();
  const result={schema:'code-analyzer.group-analysis@1',manifest,analysis_revision:'rev',repository_id:'repo',
    files:[{path:'a.as',language:'atlas',provider_id:'atlas',status:'analyzed',source_sha256:'a.as-digest',analysis:fixture('a.as')}],
    counts:{analyzed:1,failed:0,stale:0},complete:true,membership_current:true,graphs:{},
    analysis_snapshot:{schema:'code-analyzer.analysis-snapshot@1',analysis_revision:'rev',repository_id:'repo',selection_id:manifest.selection_id,complete:true,atomic_snapshot:false,snapshot_id:'seal'},
    source_index:{state:'indexed',snapshot_id:'other'}};
  h.el('group-analyze').fire('click');await flush();h.requests[1].resolve(response(result));await flush();
  assert.match(h.el('group-status').textContent,/Mismatched analysis snapshot/);
  assert.equal(h.el('group-files').children.length,0);
  h.el('group-analyze').fire('click');await flush();result.source_index.snapshot_id='seal';
  h.requests[2].resolve(response(result));await flush();
  assert.match(h.el('group-status').textContent,/Snapshot seal · retained locally/);
  assert.equal(h.el('group-files').children.length,1);
});

test('snapshot audit binds metrics and diagnostic navigation to the exact selected graph record',async()=>{
  const {spawnSync}=require('node:child_process');
  const run=spawnSync(process.env.PYTHON||'python',['-c',String.raw`
import json,tempfile
from pathlib import Path
from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.source_index import SourceIndex
from code_analyzer.language_providers.inventory import resolve_source_scope
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder); (root/'bad.py').write_text('def invalid('); (root/'good.py').write_text('f()\n')
    m=resolve_source_scope(root,{'mode':'repository','language':'python'})
    idx=SourceIndex(root); g=analyze_and_index_group(idx,{'scope':m['scope'],'selection_id':m['selection_id']})
    lens='ast_graph_view'; node=g['graphs'][lens]['graph_view']['nodes'][-1]
    selected={'lens':lens,'kind':'node','id':node['id']}
    a=idx.audit_group_snapshot(g['analysis_revision'],snapshot_id=g['analysis_snapshot']['snapshot_id'],selection=selected)
    print(json.dumps({'group':g,'audit':a}))
`],{cwd:path.resolve(__dirname,'..'),encoding:'utf8'});
  assert.equal(run.status,0,run.stderr);const {group,audit}=JSON.parse(run.stdout),h=await harness();await loadSystem(h,group);
  h.loads[0].resolve(h.api);await flush();
  h.el('system-mode').value='ast_graph_view';h.el('system-mode').fire('change');await flush();h.loads[1].resolve(h.api);await flush();
  const view=group.graphs.ast_graph_view.graph_view;
  h.mounts[1].options.onSelect(graphEvent(view,'node',audit.selection.id));await flush();
  h.el('audit-run').fire('click');await flush();const req=h.requests[2];
  assert.equal(req.action,'audit');assert.equal(req.snapshot_id,group.analysis_snapshot.snapshot_id);
  assert.deepEqual(req.selection,{lens:'ast_graph_view',kind:'node',id:audit.selection.id});
  req.resolve(response(audit));await flush();assert.match(h.el('audit-status').textContent,/agree · current/);
  assert.equal(JSON.parse(h.el('audit-metrics').textContent).metrics.diagnostics.total,1);
  assert.equal(JSON.parse(h.el('audit-selection').textContent).indexed_record.id,audit.selection.id);
  const diagnostic=h.el('audit-diagnostics').children[0].children[1];diagnostic.fire('click');await flush();
  assert.equal(h.verifications.at(-1).path,'bad.py');await h.verified(h.verifications.length-1);
  assert.equal(JSON.parse(h.el('graph-evidence').textContent).diagnostic.code,'PYTHON_SYNTAX_ERROR');
  h.el('audit-run').fire('click');await flush();const old=h.requests[3];
  h.el('system-mode').value='system';h.el('system-mode').fire('change');await flush();old.resolve(response(audit));await flush();
  assert.equal(h.el('audit-metrics').textContent,'');diagnostic.fire('click');await flush();assert.equal(h.el('audit-diagnostics').children.length,0);
});

test('audit rejects mismatched snapshot identities and historical status without explicit permission',async()=>{
  const group=systemFixture('atlas');group.source_index={state:'indexed',snapshot_id:group.analysis_snapshot.snapshot_id};
  const h=await harness();await loadSystem(h,group);h.el('audit-run').fire('click');await flush();
  const payload={schema:'code-analyzer.snapshot-consistency@1',analysis_revision:group.analysis_revision,
    snapshot_id:'wrong',status:{revision:group.analysis_revision,state:'current'},index_consistent:true,selection:null,
    diagnostics:{total:0,offset:0,limit:100,items:[]},metrics:{files:group.counts,
      graphs:Object.fromEntries([["system",group.system_graph],...Object.entries(group.graphs)].map(([lens,e])=>[lens,{nodes:e.graph_view.nodes.length,edges:e.graph_view.edges.length}])),
      relationship_count:group.relationship_evidence.records.length,diagnostics:{total:0}},checked_rows:{}};
  h.requests[2].resolve(response(payload));await flush();assert.match(h.el('audit-status').textContent,/failed/);
  h.el('audit-run').fire('click');await flush();payload.snapshot_id=group.analysis_snapshot.snapshot_id;payload.status.state='stale';
  h.requests[3].resolve(response(payload));await flush();assert.match(h.el('audit-status').textContent,/failed/);
  h.el('audit-historical').checked=true;h.el('audit-historical').fire('change');h.el('audit-run').fire('click');await flush();
  assert.equal(h.requests[4].allow_historical,true);h.requests[4].resolve(response(payload));await flush();
  assert.match(h.el('audit-status').textContent,/Historical or partial/);
});

test('structured export requests exact persisted snapshot and rejects historical or mismatched replies',async()=>{
  const group=systemFixture('atlas'), id=group.analysis_snapshot.snapshot_id;
  group.source_index={state:'indexed',snapshot_id:id};
  const h=await harness();await loadSystem(h,group);
  assert.equal(h.el('export-run').disabled,false);
  const zipped=(snapshot,state,blob=async()=>({type:'application/zip'}))=>({ok:true,headers:{get:key=>({
    'X-Code-Analysis-Snapshot':snapshot,'X-Code-Analysis-State':state,'Content-Type':'application/zip'})[key]},blob});
  h.el('export-run').fire('click');await flush();
  assert.equal(h.requests[2].url,'/api/source-scope/export');assert.equal(h.requests[2].revision,group.analysis_revision);
  assert.equal(h.requests[2].snapshot_id,id);assert.equal(h.requests[2].allow_historical,false);
  h.requests[2].resolve(zipped('wrong','current'));await flush();assert.match(h.el('export-status').textContent,/Mismatched/);
  assert.equal(h.downloads.length,0);
  h.el('export-run').fire('click');await flush();h.requests[3].resolve(zipped(id,'stale'));await flush();assert.equal(h.downloads.length,0);
  h.el('export-historical').checked=true;h.el('export-historical').fire('change');h.el('export-run').fire('click');await flush();
  assert.equal(h.requests[4].allow_historical,true);h.requests[4].resolve(zipped(id,'stale'));await flush();
  assert.equal(h.downloads.length,1);assert.equal(h.downloads[0].filename,`code-analysis-${id}.zip`);
  assert.deepEqual(h.revoked,['blob:local-export']);assert.match(h.el('export-status').textContent,/stale evidence/);
  h.el('export-run').fire('click');await flush();const body=deferred();h.requests[5].resolve(zipped(id,'current',()=>body.promise));await flush();
  h.el('scope-mode').value='single';h.el('scope-mode').fire('change');await flush();body.resolve({});await flush();
  assert.equal(h.downloads.length,1);assert.equal(h.el('export-panel').hidden,true);assert.equal(h.el('export-run').disabled,true);
});

test('structured export disabled without a persisted snapshot',async()=>{
  const group=systemFixture('python');group.source_index={state:'failed',error:'disk unavailable'};
  const h=await harness();await loadSystem(h,group);assert.equal(h.el('export-run').disabled,true);
  assert.match(h.el('export-status').textContent,/requires a persisted snapshot/);
  h.el('export-run').fire('click');await flush();assert.equal(h.requests.length,2);
});
