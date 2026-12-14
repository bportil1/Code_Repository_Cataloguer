const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {pathToFileURL} = require('node:url');
const source = fs.readFileSync(path.join(__dirname, '../code_analyzer/web/static/atlas.js'), 'utf8');
const sharedPath = process.env.PAH_SHARED_GRAPH_MODULE || path.resolve(__dirname, '../../PAH_Shared/src/pah_shared/static/interactive_graph_view.mjs');
class Element {
  constructor(){this.children=[];this.listeners={};this.attrs={};this.value='';this.hidden=false;this.disabled=false;}
  setAttribute(k,v){this.attrs[k]=v;}
  appendChild(c){this.children.push(c);return c;}
  replaceChildren(...c){this.children=c;}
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
  const raw={id:'stmt-1',kind:'statement',statement_id:'stmt-1',name:'TEST',span:{start:{line:1},end:{line:1}}};
  const op={id:'op-1',kind:'operation_candidate',statement_id:'stmt-1',name:'test',span:raw.span};
  const edge={id:'edge-1',source:'stmt-1',target:'op-1',relationship:'candidate_operation_annotation',evidence:'heuristic'};
  const snapshot={language:'atlas',relative_path:file,provider_id:'atlas',source_sha256:file+'-digest',diagnostics:[],items:[{id:raw.id,name:'TEST',kind:'statement',start_line:1,end_line:1,confidence:'unverified'}],provider_artifact:{graph:{nodes:[raw,op],edges:[edge]},statements:[{id:'stmt-1',text:'<img> TEST$'}]}};
  const graph_view={schema:'pah-shared.graph-view@1',view_id:file,source_revision:file+'-revision',graph_role:'candidate',nodes:[{id:raw.id},{id:op.id}],edges:[{id:edge.id}]};
  return {snapshot,graph_view};
}
async function harness(){
  const elements=new Map();const element=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  const el=id=>element('atlas-'+id);const requests=[],mounts=[],loads=[];
  const window={listeners:{},addEventListener(k,f){this.listeners[k]=f;},CodeAnalyzerSharedGraph:{load(){const next=deferred();loads.push(next);return next.promise;}}};
  const api={mountInteractiveGraphWorkbench(host,view,options){const m={host,view,options,destroyed:false,destroy(){this.destroyed=true;}};mounts.push(m);host.appendChild(new Element());return m;}};
  const fetch=async(url,opts)=>{if(url.startsWith('/api/atlas/files?'))return response({paths:['a.as','b.as'],total:2,offset:0,repository:'repo',has_more:false});const d=deferred();requests.push({path:JSON.parse(opts.body).path,...d});return d.promise;};
  vm.runInNewContext(source,{document:{getElementById:element,createElement:()=>new Element()},window,fetch,URLSearchParams});
  await flush();
  const select=i=>el('file-list').children[i].fire('click');
  const run=async()=>{el('analyze').fire('click');await flush();};
  const complete=async(i,file)=>{requests[i].resolve(response(fixture(file)));await flush();};
  return {el,window,api,requests,mounts,loads,select,run,complete};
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
