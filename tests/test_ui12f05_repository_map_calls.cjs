// Execute the real classic repository-map graph builders, without mounting SVG.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../code_analyzer/web/static/repository_map.js'), 'utf8');

function load(catalog, depth = '1') {
  const controls = {
    'repository-map-svg': {}, 'repository-map-canvas-wrap': {},
    'repository-map-depth': {value: depth},
    'repository-map-incoming': {checked: false},
    'repository-map-outgoing': {checked: true},
  };
  const context = {
    window: {CODEBASE_CATALOG: catalog, location: {search: ''}},
    document: {getElementById: id => controls[id]}, URLSearchParams,
  };
  const marker = '  document.querySelectorAll("[data-map-view]").forEach(button => {\n    button.addEventListener';
  const at = source.indexOf(marker);
  assert.ok(at > 0, 'real graph builders must precede event wiring');
  vm.runInNewContext(source.slice(0, at) + '\nwindow.testGraph = {callScopeGraph, callNeighborhoodGraph, canonicalNetworkPayload};\n})();', context);
  return context.window.testGraph;
}

function fixture(count) {
  const ids = Array.from({length: count}, (_, i) => `function:${i}`);
  const nodes = {root: {id:'root', node_type:'project', children: ids}};
  for (const id of ids) nodes[id] = {id, node_type:'function', name:id, children:[], metadata:{line_start:1}};
  const relationships = [];
  for (let i = 1; i < count; i++) relationships.push({source_id:ids[i-1], target_id:ids[i], relationship_type:'calls', evidence:{line:i}});
  relationships.push({source_id:ids[0], target_id:ids[1], relationship_type:'calls', evidence:{line:count+1}, metadata:{distinct:true}});
  return {root_node_id:'root', project_name:'test', nodes, relationships};
}

test('repository call scope retains all recorded functions and parallel evidence at finite depth', () => {
  const catalog = fixture(5101);
  const api = load(catalog);
  const graph = api.callScopeGraph('root');
  assert.equal(graph.ids.length, 5101);
  assert.equal(graph.edges.length, catalog.relationships.length);
  const owner = api.canonicalNetworkPayload(graph);
  assert.equal(owner.summary.edge_count, 5101);
  assert.equal(owner.edges[0].evidence.line, 1);
  assert.equal(owner.edges.at(-1).evidence.line, 5102);
  assert.equal(owner.edges.at(-1).metadata.distinct, true);
  assert.equal(owner.traversal.full_scope, true);
});

test('focused hop depth stays bounded and preserves both recorded call relationships', () => {
  const api = load(fixture(32));
  const graph = api.callNeighborhoodGraph('function:0', true);
  assert.equal(graph.ids.length, 2);
  assert.equal(graph.edges.length, 2);
  assert.equal(graph.metadata.traversal.maximumDepth, 1);
  assert.equal(graph.metadata.traversal.fullReachable, false);
  assert.equal(api.canonicalNetworkPayload(graph).edges[1].evidence.line, 33);
});

test('all-reachable chain uses a cycle-safe queue and uncapped maximum depth', () => {
  const api = load(fixture(5101), 'all');
  const graph = api.callNeighborhoodGraph('function:0', true);
  assert.equal(graph.ids.length, 5101);
  assert.equal(graph.metadata.traversal.maximumDepth, 5100);
  assert.equal(graph.edges.length, 5101);
});
