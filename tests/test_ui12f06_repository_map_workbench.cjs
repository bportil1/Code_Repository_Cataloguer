// Real shared renderer and owner graph builders in a controlled DOM. No network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {pathToFileURL} = require('node:url');
const source = fs.readFileSync(path.join(__dirname, '../code_analyzer/web/static/repository_map.js'), 'utf8');
const sharedPath = process.env.PAH_SHARED_GRAPH_MODULE || path.resolve(__dirname, '../../PAH_Shared/src/pah_shared/static/interactive_graph_view.mjs');
const hasShared = fs.existsSync(sharedPath);
class Element {
  constructor(name, doc) { this.name=name; this.ownerDocument=doc; this.attrs={}; this.children=[]; this.listeners={}; this.parent=null; this.style={}; this.hidden=false; this.value=''; }
  setAttribute(k,v){this.attrs[k]=String(v);}
  getAttribute(k){return this.attrs[k]??null;}
  removeAttribute(k){delete this.attrs[k];}
  appendChild(c){if(c.parent)c.remove();this.children.push(c);c.parent=this;return c;}
  append(...c){c.forEach(x=>this.appendChild(x));}
  remove(){if(this.parent){this.parent.children=this.parent.children.filter(x=>x!==this);this.parent=null;}}
  replaceChildren(...c){this.children.forEach(x=>x.parent=null);this.children=[];this.append(...c);}
  addEventListener(n,f){(this.listeners[n]??=[]).push(f);}
  set textContent(v){this.text=String(v);this.replaceChildren();}
  get textContent(){return this.text??'';}
  getBoundingClientRect(){return {left:0,top:0,width:1000,height:580};}
  setPointerCapture(){}
  closest(){return this.attrs['data-node-id']||this.attrs['data-edge-id']?this:null;}
  fire(n){for(const f of this.listeners[n]??[])f({target:this,button:0,preventDefault(){},stopPropagation(){}});}
}
function fixture(){
  const ids=['caller','focus','callee','unrelated','external'];
  const nodes={root:{id:'root',name:'repo',node_type:'project',children:ids}};
  ids.forEach(id=>nodes[id]={id,name:id,node_type:id==='external'?'external':'function',children:[],metadata:{line_start:1,path:`src/${id}.py`}});
  const rel=(source_id,target_id,line,relationship_type='calls')=>({source_id,target_id,relationship_type,evidence:{line},metadata:{original:true}});
  return {root_node_id:'root',project_name:'private-fixture',nodes,relationships:[rel('caller','focus',1),rel('focus','callee',2),rel('focus','callee',3),rel('unrelated','callee',4),rel('focus','external',5,'uses_import')]};
}
function load(catalog=fixture()){
  const events=[], docListeners=new Map(), winListeners=new Map(), frames=new Map();let frameId=0;
  const window={CODEBASE_CATALOG:catalog,location:{search:'',origin:'http://127.0.0.1'},
    addEventListener:(k,f)=>winListeners.set(k,f),removeEventListener:k=>winListeners.delete(k),
    requestAnimationFrame:f=>{frames.set(++frameId,f);return frameId;},cancelAnimationFrame:id=>frames.delete(id),
    CodebaseCatalogUI:{openNode:id=>events.push(id)}};
  const doc={defaultView:window,fullscreenEnabled:false,createElement(n){return new Element(n,this);},createElementNS(_ns,n){return new Element(n,this);},
    addEventListener:(k,f)=>docListeners.set(k,f),removeEventListener:k=>docListeners.delete(k)};
  const controls=new Map();
  doc.getElementById=id=>{if(!controls.has(id))controls.set(id,doc.createElement('div'));return controls.get(id);};
  const classic=[doc.createElement('button')], formats=[doc.createElement('option')];
  doc.querySelectorAll=selector=>selector==='[data-map-classic-only]'?classic:selector==='[data-map-classic-export]'?formats:[];
  const control=id=>doc.getElementById(`repository-map-${id}`);
  control('depth').value='all';control('incoming').checked=true;control('outgoing').checked=true;
  const marker='  document.querySelectorAll("[data-map-view]").forEach(button => {\n    button.addEventListener';
  const at=source.indexOf(marker);assert.ok(at>0);
  vm.runInNewContext(source.slice(0,at)+`\nwindow.testAPI={mapState,graph,callScopeGraph,callNeighborhoodGraph,importGraph,sharedPresentation,canonicalNetworkPayload,showSharedGraph,sharedSelection,destroyShared,renderMap,setLoader(fn){loadSharedGraph=fn;},setClassic(fn){renderSvg=fn;},get workbench(){return sharedWorkbench;},get snapshot(){return activeSharedSnapshot;}};})();`,{window,document:doc,URLSearchParams});
  function flush(){let count=0;while(frames.size){assert.ok(++count<10000);const pending=[...frames];frames.clear();pending.forEach(([,f])=>f());}}
  return {api:window.testAPI,control,events,classic,formats,docListeners,winListeners,frames,flush};
}
const json=x=>JSON.parse(JSON.stringify(x));
const flatten=x=>[x,...x.children.flatMap(flatten)];
test('projection keeps signed Call Path branches, original records, and explicit lens coverage',()=>{
  const {api}=load();api.mapState.viewMode='call-path';api.mapState.lens='calls';
  const g=api.callNeighborhoodGraph('focus',true);const owner=json(api.canonicalNetworkPayload(g));
  const p=api.sharedPresentation(g,1);
  const at=id=>p.view.nodes.find(n=>n.id===id).position.y;
  assert.ok(at('caller')<at('focus')&&at('focus')<at('callee'));
  assert.equal(p.ids.has('unrelated'),false,'directional branch may not mix caller and callee hops');
  assert.equal(p.view.edges.length,3);assert.equal(p.rawEdges[2].evidence.line,3);
  assert.equal(p.view.display.coverage.total_nodes,3);assert.equal(p.view.display.coverage.total_edges,3);
  assert.deepEqual(json(api.canonicalNetworkPayload(g)),owner);
  assert.notEqual(api.sharedPresentation(g,2).view.source_revision,p.view.source_revision);
  p.rawEdges[2].evidence.line=99;assert.equal(g.edges[2].evidence.line,3);
});
test('association quantities are not source traces; invalid endpoints fail rather than truncate',()=>{
  const {api}=load();api.mapState.lens='similarity';
  const g=api.graph(['focus','callee'],[{source_id:'focus',target_id:'callee',relationship_type:'similarity',score:0}], 'focus');
  const edge=api.sharedPresentation(g,1).view.edges[0];
  assert.equal(edge.directed,false);assert.equal(edge.traceable,false);assert.equal(edge.presentation.annotation,'0.00');
  const invalid=api.graph(['focus'],g.edges,'focus');assert.throws(()=>api.sharedPresentation(invalid,2),/absent endpoint/);
  const imports=api.importGraph('focus');assert.equal(api.sharedPresentation(imports,3).view.edges[0].directed,true);
});
test('real workbench selection, update, parallel evidence, controls and cleanup',{skip:!hasShared},async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);const h=load(),a=h.api;
  a.mapState.renderer='shared';a.mapState.viewMode='call-path';a.mapState.selectedId='focus';a.mapState.requestSerial=1;
  const graph=a.callNeighborhoodGraph('focus',true);a.showSharedGraph(shared,graph,1);h.flush();
  const w=a.workbench;assert.equal(w.viewer.coverage.rendered_nodes,3);assert.equal(w.viewer.coverage.rendered_edges,3);
  assert.equal(w.viewer.renderMode,'viewport');assert.equal(h.control('canvas-wrap').hidden,true);assert.equal(h.classic[0].hidden,true);
  assert.equal(h.control('shared').hidden,false);assert.equal(h.formats[0].disabled,true);
  const text=label=>flatten(h.control('shared')).find(x=>x.name==='button'&&x.textContent===label);
  for(const label of ['Export viewport SVG','Export viewport PNG','Export supplied graph SVG','Export supplied graph JSON','Fullscreen','Open new window'])assert.ok(text(label));
  w.viewer.select('edge','relationship-2');h.flush();
  const result=JSON.parse(h.control('edge-inspector-text').textContent);
  assert.equal(result.selected_record.evidence.line,3);assert.equal(result.parallel_records.length,2);
  assert.equal(h.control('edge-inspector').hidden,false);
  text('Overview').fire('click');assert.equal(h.control('edge-inspector').hidden,true);
  w.viewer.select('node','callee');assert.deepEqual(h.events,['callee']);
  const stale={...w.viewer.identity,kind:'edge',id:'relationship-2'};
  a.mapState.requestSerial=2;a.mapState.selectedId='callee';a.showSharedGraph(shared,a.callNeighborhoodGraph('callee',true),2);h.flush();
  assert.equal(a.workbench,w,'reuse shell on owner refocus');assert.equal(h.control('edge-inspector').hidden,true);
  a.sharedSelection(stale);assert.equal(h.control('edge-inspector').hidden,true);
  a.destroyShared();assert.equal(h.control('shared').children.length,0);assert.equal(h.control('canvas-wrap').hidden,false);
  assert.equal(h.classic[0].hidden,false);assert.equal(h.formats[0].disabled,false);assert.equal(h.frames.size,0);
  assert.equal(h.docListeners.size,0);assert.equal(h.winListeners.size,0);
});
test('large owner projection has no adapter limit and validates with shared contract',{skip:!hasShared},async()=>{
  const shared=await import(pathToFileURL(sharedPath).href);const count=5101;
  const ids=Array.from({length:count},(_,i)=>`fn:${i}`);
  const nodes={root:{id:'root',node_type:'project',children:ids}};
  ids.forEach(id=>nodes[id]={id,name:id,node_type:'function',children:[]});
  const relationships=Array.from({length:15101},(_,i)=>({source_id:ids[i%count],target_id:ids[(i+1)%count],relationship_type:'calls',evidence:{line:i}}));
  const {api}=load({root_node_id:'root',project_name:'large',nodes,relationships});api.mapState.lens='calls';
  const model=shared.validateInteractiveGraphView(api.sharedPresentation(api.callScopeGraph('root'),1).view);
  assert.equal(model.nodes.length,count);assert.equal(model.edges.length,15101);
});

test('async module loading cannot revive an old preview; missing workbench falls back to same owner graph',{skip:!hasShared},async()=>{
  const shared=await import(pathToFileURL(sharedPath).href),h=load(),a=h.api;
  const classic=[];a.setClassic(g=>{classic.push(g);a.mapState.currentGraph=g;});
  a.mapState.lens='calls';a.mapState.selectedId='focus';a.mapState.renderer='shared';
  let resolve; a.setLoader(()=>new Promise(r=>{resolve=r;}));
  const pending=a.renderMap();
  a.mapState.renderer='classic';await a.renderMap();resolve(shared);await pending;
  assert.equal(a.workbench,null);assert.equal(classic.length,1);
  assert.equal(h.control('canvas-wrap').hidden,false);
  a.mapState.renderer='shared';a.setLoader(()=>Promise.reject(new Error('missing package')));
  await a.renderMap();assert.equal(classic.length,2);assert.match(h.control('status').textContent,/missing package.*Showing Classic/);
  assert.equal(classic[1].edges.length,4);assert.equal(a.workbench,null);
  a.setLoader(()=>Promise.resolve(shared));await a.renderMap();h.flush();assert.ok(a.workbench);
  a.mapState.renderer='classic';await a.renderMap();assert.equal(a.workbench,null);assert.equal(h.frames.size,0);
});
