// Projection of retained candidate evidence. No source reads or new resolution.
(function(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.CodeAnalyzerCrossFileView = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function() {
  function project(result) {
    const candidates = result.cross_file_candidates;
    const entry = result.graphs?.graph_view;
    if (!candidates || !entry || entry.graph_view.source_revision !== result.analysis_revision) return null;
    const evidence = new Map(entry.evidence.map(e => [e.id, e]));
    const local = new Map();
    const key = (source, id) => JSON.stringify([source, id]);
    for (const e of entry.evidence) if (e.kind === "node") local.set(key(e.source_id,e.local_id),e.id);
    const outcomes = candidates.references;
    const byNode = new Map(), included = new Set();
    let missing = 0;
    for (const outcome of outcomes) {
      const id = local.get(key(outcome.reference.source_id,outcome.reference.local_id));
      if (!id) { ++missing; continue; }
      included.add(id);
      if (!byNode.has(id)) byNode.set(id,[]);
      byNode.get(id).push(outcome);
    }
    const edges = entry.graph_view.edges.filter(e => evidence.get(e.id)?.kind === "cross_file_edge");
    for (const e of edges) { included.add(e.source); included.add(e.target); }
    const nodes = entry.graph_view.nodes.filter(n => included.has(n.id)).map(n => {
      const matches = byNode.get(n.id);
      return matches ? {...n, presentation:{...n.presentation,
        tooltip:matches.map(o => o.status.replaceAll("_"," ")).join(", ")}} : n;
    });
    const ids = new Set([...nodes.map(n => n.id), ...edges.map(e => e.id)]);
    const graph_view = {...entry.graph_view, view_id:"code-analyzer:cross-file:" + result.analysis_revision,
      graph_role:"code_analyzer.group_cross_file", title:"Cross-file identity candidates — unverified",
      nodes, edges, display:{layout:"recorded",coverage:{scope:"exhaustive",total_nodes:nodes.length,total_edges:edges.length}}};
    return {graph_view,evidence:entry.evidence.filter(e => ids.has(e.id)),byNode,missing};
  }
  return {project};
});
