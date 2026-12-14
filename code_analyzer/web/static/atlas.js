(() => {
  const byId = id => document.getElementById(id);
  const root = byId("atlas-view");
  if (!root) return;
  const fileList = byId("atlas-file-list");
  const fileStatus = byId("atlas-files-status");
  const runStatus = byId("atlas-analysis-status");
  const overview = byId("atlas-overview");
  const nodeList = byId("atlas-node-list");
  const nodeDetail = byId("atlas-node-detail");
  const diagnostics = byId("atlas-diagnostics");
  const filter = byId("atlas-filter");
  const nodeFilter = byId("atlas-node-search");
  const analyze = byId("atlas-analyze");
  const prev = byId("atlas-prev");
  const next = byId("atlas-next");
  const pageLabel = byId("atlas-page-label");
  const graphHost = byId("atlas-graph-host");
  const graphStatus = byId("atlas-graph-status");
  const graphRetry = byId("atlas-graph-retry");
  const graphDetail = byId("atlas-graph-detail");
  const graphEvidence = byId("atlas-graph-evidence");
  let selectedPath = null;
  let offset = 0;
  let generation = 0;
  let snapshot = null;
  let graphView = null;
  let graphWorkbench = null;
  let graphAttempt = 0;
  const pageSize = 100;

  async function jsonRequest(url, options) {
    const res = await fetch(url, options);
    const result = await res.json().catch(() => ({error: `Non-JSON response (HTTP ${res.status})`}));
    if (!res.ok) throw new Error(result.error || `HTTP ${res.status}`);
    return result;
  }

  function clearGraph() {
    // Invalidate callbacks before destroying a live/detached workbench.
    ++graphAttempt;
    const old = graphWorkbench;
    graphWorkbench = null;
    old?.destroy();
    graphHost.replaceChildren();
    graphHost.hidden = true;
    graphDetail.hidden = true;
    graphEvidence.textContent = "";
    graphRetry.hidden = true;
    graphStatus.textContent = "Analyze a file to visualize its graph.";
  }

  function clearAnalysis() {
    snapshot = null;
    graphView = null;
    clearGraph();
    nodeList.replaceChildren();
    nodeDetail.replaceChildren();
    overview.replaceChildren();
    diagnostics.textContent = "No analysis yet.";
  }

  async function showGraph(data, view, current) {
    clearGraph();
    const attempt = graphAttempt;
    const active = () => current === generation && attempt === graphAttempt &&
      snapshot === data && graphView === view && selectedPath === data.relative_path;
    const owner = data.provider_artifact?.graph;
    if (!view || !owner) {
      graphStatus.textContent = "Graph projection unavailable in this analysis response. The structural table remains available.";
      return;
    }
    if (!view.nodes.length) {
      graphStatus.textContent = "No graph nodes were returned by the parser for this file.";
      return;
    }
    graphStatus.textContent = `Loading shared viewer: ${view.nodes.length} nodes, ${view.edges.length} relationships…`;
    try {
      const api = await window.CodeAnalyzerSharedGraph.load();
      if (!active()) return;
      const nodes = new Map(owner.nodes.map(record => [record.id, record]));
      const edges = new Map(owner.edges.map(record => [record.id, record]));
      const statements = new Map((data.provider_artifact.statements || []).map(record => [record.id, record]));
      graphHost.hidden = false;
      graphWorkbench = api.mountInteractiveGraphWorkbench(graphHost, view, {
        renderMode: "viewport", allowProgressiveRendering: true,
        edgeAnnotations: true, showEdgeAnnotationControl: true,
        onSelect: event => {
          if (!active() || event.view_id !== view.view_id ||
              event.source_revision !== view.source_revision || event.graph_role !== view.graph_role) return;
          const record = event.kind === "node" ? nodes.get(event.id) :
            event.kind === "edge" ? edges.get(event.id) : null;
          if (!record) return;
          const nodeEvidence = node => ({record: node, statement_text: statements.get(node?.statement_id)?.text});
          const detail = event.kind === "node" ? nodeEvidence(record) : {
            record, source: nodeEvidence(nodes.get(record.source)), target: nodeEvidence(nodes.get(record.target)),
          };
          graphEvidence.textContent = JSON.stringify({relative_path: data.relative_path,
            source_sha256: data.source_sha256, ...detail}, null, 2);
          graphDetail.hidden = false;
        },
        onViewportChange: frame => {
          if (active() && !frame.selection) {
            graphDetail.hidden = true;
            graphEvidence.textContent = "";
          }
        },
      });
      graphStatus.textContent = `${view.nodes.length} nodes · ${view.edges.length} relationships · full supplied single-file graph. Candidate evidence only; not execution flow.`;
    } catch (error) {
      if (!active()) return;
      clearGraph();
      graphStatus.textContent = `Shared graph unavailable: ${error.message}. The structural table remains available.`;
      graphRetry.hidden = false;
    }
  }

  function showFiles(data) {
    fileList.replaceChildren();
    const entries = data.paths || [];
    for (const path of entries) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "atlas-file-entry";
      button.setAttribute("role", "option");
      button.setAttribute("aria-selected", String(path === selectedPath));
      button.textContent = path;
      button.addEventListener("click", () => {
        ++generation;
        selectedPath = path;
        clearAnalysis();
        fileList.querySelectorAll(".atlas-file-entry").forEach(el =>
          el.setAttribute("aria-selected", String(el === button)));
        analyze.disabled = false;
        runStatus.textContent = `Selected: ${path}. Run structural analysis.`;
      });
      fileList.appendChild(button);
    }
    fileStatus.textContent = `${data.total} ATLAS files in ${data.repository}; showing ${entries.length}.`;
    pageLabel.textContent = data.total ? `${data.offset + 1}–${data.offset + entries.length} / ${data.total}` : "0 files";
    prev.disabled = data.offset <= 0;
    next.disabled = !data.has_more;
  }

  async function loadFiles(newOffset = 0) {
    const current = ++generation;
    offset = newOffset;
    selectedPath = null;
    analyze.disabled = true;
    prev.disabled = true;
    next.disabled = true;
    fileList.replaceChildren();
    clearAnalysis();
    runStatus.textContent = "Select an ATLAS source file to run the ATLAS parser.";
    fileStatus.textContent = "Finding ATLAS sources…";
    try {
      const params = new URLSearchParams({offset: String(offset), limit: String(pageSize), q: filter.value.trim()});
      const data = await jsonRequest(`/api/atlas/files?${params}`);
      if (current !== generation) return;
      showFiles(data);
    } catch (error) {
      if (current === generation) fileStatus.textContent = error.message;
    }
  }

  function addLine(parent, label, value) {
    const span = document.createElement("span");
    span.textContent = `${label}: ${value}`;
    parent.appendChild(span);
  }

  function showNodes() {
    const data = snapshot;
    nodeList.replaceChildren();
    if (!data) return;
    const term = nodeFilter.value.trim().toLowerCase();
    const entries = (data.items || []).filter(node =>
      !term || [node.name, node.kind, node.start_line, node.end_line].join(" ").toLowerCase().includes(term));
    const table = document.createElement("table");
    table.className = "atlas-node-table";
    const head = document.createElement("thead");
    const heading = document.createElement("tr");
    for (const col of ["Line(s)", "Kind", "Name", "Confidence"]) {
      const th = document.createElement("th");
      th.textContent = col;
      heading.appendChild(th);
    }
    head.appendChild(heading);
    table.appendChild(head);
    const body = document.createElement("tbody");
    for (const node of entries) {
      const row = document.createElement("tr");
      const linkCell = document.createElement("td");
      const link = document.createElement("button");
      link.type = "button";
      link.textContent = node.start_line === node.end_line ? String(node.start_line) : `${node.start_line}–${node.end_line}`;
      link.title = "Inspect structural candidate";
      link.addEventListener("click", () => {
        nodeDetail.replaceChildren();
        const detail = document.createElement("div");
        detail.className = "atlas-overview-list";
        addLine(detail, "File", data.relative_path);
        addLine(detail, "Lines", link.textContent);
        addLine(detail, "Kind", node.kind);
        addLine(detail, "Name", node.name);
        addLine(detail, "Candidate", node.id);
        addLine(detail, "Interpretation", node.confidence);
        nodeDetail.appendChild(detail);
      });
      linkCell.appendChild(link);
      row.appendChild(linkCell);
      for (const value of [node.kind, node.name, node.confidence]) {
        const cell = document.createElement("td");
        cell.textContent = String(value ?? "");
        row.appendChild(cell);
      }
      body.appendChild(row);
    }
    table.appendChild(body);
    nodeList.appendChild(table);
  }

  async function analyzeSelected() {
    if (!selectedPath) return;
    const requestedPath = selectedPath;
    const current = ++generation;
    clearAnalysis();
    analyze.disabled = true;
    runStatus.textContent = `Running ATLAS parser on ${requestedPath}…`;
    try {
      const data = await jsonRequest("/api/atlas/analyze", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({path: requestedPath}),
      });
      if (current !== generation) return;
      if (data.snapshot?.language !== "atlas" || data.snapshot.relative_path !== requestedPath) {
        throw new Error("Provider returned a mismatched source");
      }
      snapshot = data.snapshot;
      graphView = data.graph_view;
      const summary = document.createElement("div");
      summary.className = "atlas-overview-list";
      addLine(summary, "Provider", snapshot.provider_id);
      addLine(summary, "Items", snapshot.items.length);
      addLine(summary, "Source SHA-256", snapshot.source_sha256.slice(0, 16) + "…");
      addLine(summary, "Grammar verified", "No");
      addLine(summary, "Hardware semantics verified", "No");
      overview.replaceChildren(summary);
      runStatus.textContent = `Parsed ${requestedPath}; ${snapshot.items.length} structural candidates, ${snapshot.diagnostics.length} diagnostics. Source bytes verified before/after parsing. No IEEE 716 semantic certification.`;
      diagnostics.replaceChildren();
      if (!snapshot.diagnostics.length) diagnostics.textContent = "No parser diagnostics for this file.";
      for (const message of snapshot.diagnostics) {
        const p = document.createElement("p");
        p.textContent = message;
        diagnostics.appendChild(p);
      }
      showNodes();
      void showGraph(snapshot, graphView, current);
    } catch (error) {
      if (current === generation) runStatus.textContent = error.message;
    } finally {
      if (current === generation) analyze.disabled = !selectedPath;
    }
  }

  byId("atlas-refresh").addEventListener("click", () => loadFiles(0));
  filter.addEventListener("keydown", event => {if (event.key === "Enter") loadFiles(0);});
  prev.addEventListener("click", () => loadFiles(Math.max(0, offset - pageSize)));
  next.addEventListener("click", () => loadFiles(offset + pageSize));
  analyze.addEventListener("click", analyzeSelected);
  nodeFilter.addEventListener("input", showNodes);
  graphRetry.addEventListener("click", () => {
    if (snapshot) void showGraph(snapshot, graphView, generation);
  });
  window.addEventListener("pagehide", () => { ++generation; clearGraph(); });
  window.addEventListener("pageshow", event => {
    if (!event.persisted) return;
    analyze.disabled = !selectedPath;
    if (snapshot) void showGraph(snapshot, graphView, generation);
    else if (!selectedPath) void loadFiles(offset);
    else runStatus.textContent = `Selected: ${selectedPath}. Run structural analysis.`;
  });
  // Active repository changes force document reload via repository_session.js.
  // Page initialization must still explicitly load the source inventory.
  loadFiles(0);
})();
