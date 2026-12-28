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
  const languageSelect = byId("atlas-language");
  const dialectControls = byId("atlas-dialect-controls");
  const language = () => languageSelect?.value === "python" ? "python" : "atlas";
  const apiPrefix = () => language() === "python" ? "/api/python-syntax" : "/api/atlas";
  const languageLabel = () => language() === "python" ? "Python" : "ATLAS";
  const dialectProfile = byId("atlas-dialect-profile");
  const dialectOptions = byId("atlas-dialect-options");
  const symbolProfile = byId("atlas-symbol-profile");
  const coveragePanel = byId("atlas-coverage-panel");
  const coverageDetail = byId("atlas-coverage");
  const prev = byId("atlas-prev");
  const next = byId("atlas-next");
  const pageLabel = byId("atlas-page-label");
  const graphHost = byId("atlas-graph-host");
  const graphMode = byId("atlas-graph-mode");
  const graphStatus = byId("atlas-graph-status");
  const graphRetry = byId("atlas-graph-retry");
  const graphDetail = byId("atlas-graph-detail");
  const graphEvidence = byId("atlas-graph-evidence");
  const sourceText = byId("atlas-source-text");
  const sourceStatus = byId("atlas-source-status");
  const sourceLocate = byId("atlas-source-locate");
  const sourceVerify = byId("atlas-source-verify");
  const sourceMatches = byId("atlas-source-matches");
  const sourceExcerpt = byId("atlas-source-excerpt");
  const edgeEndpoints = byId("atlas-edge-endpoints");
  let sourceView = null;
  let sourceOffsets = [];
  let records = null;
  let selection = null;
  let selectionSerial = 0;
  let sourceStale = false;
  let rows = new Map();
  let selectedPath = null;
  let offset = 0;
  let generation = 0;
  let snapshot = null;
  let graphView = null;
  let candidateView = null;
  let syntaxView = null;
  let sequenceView = null;
  let controlView = null;
  let semanticViews = {};
  const semanticLens = () => graphMode.value.startsWith("semantic-");
  const semanticView = () => semanticViews[graphMode.value.slice(9)];
  const controlLens = () => graphMode.value === "control";
  const treeLens = () => graphMode.value !== "candidate";
  const sequenceLens = () => graphMode.value === "sequence";
  function updateLensOptions() {
    const candidate = byId("atlas-mode-candidate");
    const syntax = byId("atlas-mode-syntax");
    const sequence = byId("atlas-mode-sequence");
    const control = byId("atlas-mode-control");
    if (control) control.disabled = !controlView;
    if (candidate) candidate.disabled = !candidateView || language() === "python";
    if (syntax) syntax.disabled = !syntaxView;
    if (sequence) sequence.disabled = !sequenceView;
    for (const key of ["data", "calls", "signals", "resources", "timing", "databus"]) {
      const option = byId("atlas-mode-semantic-" + key);
      if (option) option.disabled = !semanticViews[key];
    }
    graphMode.disabled = [candidateView, syntaxView, sequenceView, controlView, ...Object.values(semanticViews)].filter(Boolean).length < 2;
  }
  let tableItems = [];
  let graphWorkbench = null;
  let graphAttempt = 0;
  const pageSize = 100;
  const recordSearch = window.CodeAnalyzerAtlasRecordSearch;
  let nodeOffset = 0;
  function nodeMatches() {
    const match = recordSearch.compile(nodeFilter.value);
    return tableItems.filter(n => match({id:n.id,name:n.name,kind:n.kind,status:n.confidence,
      path:snapshot?.relative_path,parent:n.parent_id,start_line:n.start_line,end_line:n.end_line,type:"node"}));
  }
  const scopeMode = byId("atlas-scope-mode");
  const scopePanel = byId("atlas-scope-panel");
  const scopeDirectoryPanel = byId("atlas-scope-directory-panel");
  const scopeDirectory = byId("atlas-scope-directory");
  const scopeStatus = byId("atlas-scope-status");
  const scopeMembers = byId("atlas-scope-members");
  const scopePreview = byId("atlas-scope-preview");
  const scopeClear = byId("atlas-scope-clear");
  const mode = () => scopeMode?.value || "single";
  const selectedPaths = new Set();
  let scopeSerial = 0;
  let reviewedScope = null;
  let groupResult = null;
  const groupAnalyze = byId("atlas-group-analyze");
  const groupWorkers = byId("atlas-group-workers");
  const groupPanel = byId("atlas-group-results");
  const groupStatus = byId("atlas-group-status");
  const groupFiles = byId("atlas-group-files");
  const revisionRun = byId("atlas-revision-run"), revisionHistorical = byId("atlas-revision-historical");
  const revisionStatus = byId("atlas-revision-status"), revisionReport = byId("atlas-revision-report");
  let revisionSerial = 0;
  function resetRevisionCheck() {
    ++revisionSerial;
    revisionRun.disabled = !groupResult?.analysis_snapshot || groupResult.source_index?.state !== "indexed";
    revisionStatus.textContent = "";
    revisionReport.hidden = true;
    revisionReport.textContent = "";
  }
  revisionHistorical.addEventListener("change", resetRevisionCheck);
  revisionRun.addEventListener("click", async () => {
    const group = groupResult;
    if (!group?.analysis_snapshot || group.source_index?.state !== "indexed" || revisionRun.disabled) return;
    const serial = ++revisionSerial;
    const active = () => groupResult === group && serial === revisionSerial;
    revisionRun.disabled = true;
    revisionReport.hidden = true;
    revisionStatus.textContent = "Checking retained revision metadata…";
    try {
      const report = await jsonRequest("/api/source-scope/revision-compatibility", {method:"POST",
        headers:{"Content-Type":"application/json"}, body:JSON.stringify({
          revision:group.analysis_revision, snapshot_id:group.analysis_snapshot.snapshot_id,
          allow_historical:revisionHistorical.checked})});
      if (!active()) return;
      if (report.schema !== "code-analyzer.revision-compatibility@1" ||
          report.analysis_revision !== group.analysis_revision || report.snapshot_id !== group.analysis_snapshot.snapshot_id)
        throw new Error("Mismatched compatibility response");
      revisionStatus.textContent = `Declared versions · ${JSON.stringify(report.status_counts)} · source ${report.source_status.state}. No migration performed.`;
      revisionReport.textContent = JSON.stringify(report,null,2);
      revisionReport.hidden = false;
    } catch (error) {
      if (active()) revisionStatus.textContent = `Compatibility check failed: ${error.message}`;
    } finally { if (active()) revisionRun.disabled = false; }
  });

  const crossVerifyRun = byId("atlas-cross-verify-run");
  const crossVerifyHistorical = byId("atlas-cross-verify-historical");
  const crossVerifyStatus = byId("atlas-cross-verify-status");
  const crossVerifyReport = byId("atlas-cross-verify-report");
  let crossVerifySerial = 0;
  function resetCrossVerify() {
    ++crossVerifySerial;
    crossVerifyRun.disabled = !groupResult?.analysis_snapshot || groupResult.source_index?.state !== "indexed";
    crossVerifyHistorical.checked = false;
    crossVerifyStatus.textContent = "";
    crossVerifyReport.hidden = true;
    crossVerifyReport.textContent = "";
  }
  crossVerifyHistorical.addEventListener("change", resetCrossVerifyFlag);
  function resetCrossVerifyFlag() {
    const checked = crossVerifyHistorical.checked;
    resetCrossVerify();
    crossVerifyHistorical.checked = checked;
  }
  crossVerifyRun.addEventListener("click", async () => {
    const group = groupResult;
    if (!group?.analysis_snapshot || group.source_index?.state !== "indexed" || crossVerifyRun.disabled) return;
    const serial = ++crossVerifySerial;
    const active = () => groupResult === group && serial === crossVerifySerial;
    crossVerifyRun.disabled = true;
    crossVerifyStatus.textContent = "Verifying retained cross-file evidence…";
    crossVerifyReport.hidden = true;
    try {
      const report = await jsonRequest("/api/source-scope/verify-cross-file", {method:"POST",
        headers:{"Content-Type":"application/json"}, body:JSON.stringify({
          revision:group.analysis_revision, snapshot_id:group.analysis_snapshot.snapshot_id,
          allow_historical:crossVerifyHistorical.checked})});
      if (!active()) return;
      if (report.schema !== "code-analyzer.cross-file-verification@1" ||
          report.analysis_revision !== group.analysis_revision || report.snapshot_id !== group.analysis_snapshot.snapshot_id)
        throw new Error("Mismatched verification response");
      crossVerifyStatus.textContent = `${report.status} · ${report.counts.candidate_edges} candidate links · source ${report.source_status.state}. Semantic linkage remains unverified.`;
      crossVerifyReport.textContent = JSON.stringify(report,null,2);
      crossVerifyReport.hidden = false;
    } catch (error) {
      if (active()) crossVerifyStatus.textContent = `Verification failed: ${error.message}`;
    } finally { if (active()) crossVerifyRun.disabled = false; }
  });

  const exportPanel = byId("atlas-export-panel");
  const exportRun = byId("atlas-export-run");
  const exportHistorical = byId("atlas-export-historical");
  const exportFormat = byId("atlas-export-format");
  const exportStatus = byId("atlas-export-status");
  let exportSerial = 0;
  function exportEnabled() {
    return !!groupResult?.analysis_snapshot &&
      (groupResult.source_index?.state === "indexed" || exportHistorical?.checked === true);
  }
  function resetExport() {
    revisionHistorical.checked = false;
    resetRevisionCheck();
    resetCrossVerify();
    ++exportSerial;
    if (exportPanel) exportPanel.hidden = !groupResult?.analysis_snapshot;
    if (exportHistorical) exportHistorical.checked = false;
    if (exportRun) exportRun.disabled = !exportEnabled();
    if (exportStatus) exportStatus.textContent = groupResult?.analysis_snapshot && groupResult.source_index?.state !== "indexed"
      ? "Historical export requires a retained snapshot. Enable the checkbox to attempt verification, or reanalyze after resolving the index failure." : "";
  }
  exportFormat?.addEventListener("change", () => {
    ++exportSerial;
    exportRun.disabled = !exportEnabled();
    exportStatus.textContent = "";
  });
  exportHistorical?.addEventListener("change", () => {
    ++exportSerial;
    exportRun.disabled = !exportEnabled();
    exportStatus.textContent = "";
  });
  exportRun?.addEventListener("click", async () => {
    const group = groupResult;
    if (!group?.analysis_snapshot || !exportEnabled() || exportRun.disabled) return;
    const serial = ++exportSerial, historical = exportHistorical.checked === true;
    const canonical = exportFormat.value === "json";
    const active = () => groupResult === group && serial === exportSerial;
    const snapshotId = group.analysis_snapshot.snapshot_id;
    exportRun.disabled = true;
    exportStatus.textContent = "Verifying retained snapshot and preparing local export…";
    try {
      const response = await fetch(canonical ? "/api/source-scope/export-canonical" : "/api/source-scope/export", {method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({revision:group.analysis_revision,snapshot_id:snapshotId,allow_historical:historical})});
      if (!active()) return;
      if (!response.ok) throw new Error((await response.json()).error || "Export failed");
      const state = response.headers.get("X-Code-Analysis-State");
      if (response.headers.get("X-Code-Analysis-Snapshot") !== snapshotId ||
          !["current","stale","partial"].includes(state) || (state !== "current" && !historical) ||
          !response.headers.get("Content-Type")?.startsWith(canonical ? "application/json" : "application/zip")) {
        throw new Error("Mismatched export response");
      }
      const blob = await response.blob();
      if (!active()) return;
      const url = URL.createObjectURL(blob);
      try {
        const anchor = document.createElement("a");
        anchor.href = url; anchor.download = `code-analysis-${snapshotId}.${canonical ? "json" : "zip"}`;
        document.body.appendChild(anchor); anchor.click(); anchor.remove();
      } finally { window.setTimeout(() => URL.revokeObjectURL(url), 0); }
      exportStatus.textContent = `Download requested · ${state} evidence · ${snapshotId}. Archive includes retained source text.`;
    } catch (error) {
      if (active()) exportStatus.textContent = `Export failed: ${error.message}`;
    } finally { if (active()) exportRun.disabled = !exportEnabled(); }
  });
  const groupCandidates = byId("atlas-group-candidates");
  const groupCandidateEvidence = byId("atlas-group-candidate-evidence");
  groupCandidates?.addEventListener("toggle", () => {
    const data = groupResult?.cross_file_candidates;
    if (groupCandidateEvidence) groupCandidateEvidence.textContent = groupCandidates.open && data
      ? JSON.stringify(data, null, 2) : "";
  });

  const relationshipPanel = byId("atlas-group-relationships");
  const relationshipSummary = byId("atlas-group-relationship-summary");
  const relationshipEvidence = byId("atlas-group-relationship-evidence");
  const relationshipPrev = byId("atlas-group-relationship-prev");
  const relationshipNext = byId("atlas-group-relationship-next");
  const relationshipPage = byId("atlas-group-relationship-page");
  let relationshipOffset = 0;
  const rel = name => byId(`atlas-rel-${name}`);
  const relationshipFilters = ["kind", "status", "facet", "source-path", "target-path"];
  const traversalFields = ["level", "operation", "seed", "target", "direction", "depth", "historical"];
  const relValue = name => {
    const value = rel(name)?.value || "";
    return ["source-path", "target-path", "seed", "target"].includes(name) ? value : value.trim();
  };
  let traversalSerial = 0, traversalPage = null, traversalRequest = null;
  function filteredRelationships() {
    const records = groupResult?.relationship_evidence?.records || [];
    const kind = relValue("kind"), status = relValue("status"), facet = relValue("facet");
    const source = relValue("source-path"), target = relValue("target-path");
    return records.filter(r => (!kind || r.kind === kind) && (!status || r.status === status) &&
      (!facet || r.facets.includes(facet)) && (!source || r.source.path === source) &&
      (!target || r.targets.some(t => t.path === target)));
  }
  function clearTraversal() {
    ++traversalSerial; traversalPage = traversalRequest = null;
    for (const name of ["result-status", "result"]) if (rel(name)) rel(name).textContent = "";
    rel("result-links")?.replaceChildren();
    for (const name of ["prev", "next"]) if (rel(name)) rel(name).disabled = true;
  }
  async function runTraversal(offset = 0) {
    const group = groupResult;
    if (!group) return;
    const serial = ++traversalSerial;
    const active = () => serial === traversalSerial && groupResult === group;
    const level = relValue("level") || "file", operation = relValue("operation") || "neighborhood";
    const request = {action:"traverse", revision:group.analysis_revision, level, operation,
      allow_historical:!!rel("historical")?.checked, limit:100, offset};
    for (const key of ["kind", "status", "facet"]) if (relValue(key)) request[key] = relValue(key);
    if (operation !== "cycles") request.seed = relValue("seed");
    if (operation === "path") request.target = relValue("target");
    if (operation === "neighborhood") {
      request.direction = relValue("direction") || "outgoing";
      if (relValue("depth")) request.depth = Number(relValue("depth"));
    }
    traversalRequest = request;
    traversalPage = null;
    rel("result-links").replaceChildren(); rel("result").textContent = "";
    rel("prev").disabled = rel("next").disabled = true;
    rel("result-status").textContent = "Querying local revision…";
    try {
      const data = await jsonRequest("/api/source-index/group-query", {method:"POST",
        headers:{"Content-Type":"application/json"}, body:JSON.stringify(request)});
      if (!active()) return;
      if (data.schema !== "code-analyzer.relationship-traversal@1" || data.analysis_revision !== group.analysis_revision ||
          data.status?.revision !== group.analysis_revision || data.operation !== operation || data.level !== level ||
          data.offset !== offset || !Array.isArray(data.items)) throw new Error("Invalid or mismatched traversal response");
      traversalPage = data;
      const outcome = operation === "path" ? (data.found ? `Shortest evidence path: ${data.distance} links.` : "No recorded directed path.") :
        operation === "cycles" ? `${data.cycle_component_count} cyclic components.` : `${data.reached_node_count} reached endpoints.`;
      rel("result-status").textContent = `${data.status.state} index · ${data.scope_coverage} coverage. ${outcome} ` +
        `${data.total ? offset + 1 : 0}–${Math.min(data.total,offset+data.items.length)} of ${data.total}. ` + data.limitations.join(" ");
      rel("result").textContent = JSON.stringify(data.items,null,2);
      rel("prev").disabled = offset === 0;
      rel("next").disabled = offset + data.limit >= data.total;
      // Use retained group records for navigation, not untrusted endpoint spans.
      // Historical results are readable but not offered as current source links.
      if (data.status.state === "current") for (const link of data.items) {
        if (!link.source || !link.target) continue;
        const line = document.createElement("div");
        for (const [role, endpoint] of [["Source",link.source],["Target",link.target]]) {
          const row = group.files.find(f => f.source_id === endpoint.source_id && f.path === endpoint.path &&
            f.status === "analyzed" && f.source_sha256 === endpoint.source_sha256);
          if (!row || !fileLens[endpoint.lens]) continue;
          const mapping = group.graphs?.[endpoint.lens]?.evidence?.find(m => m.id === endpoint.graph_node_id &&
            m.source_id === endpoint.source_id && m.local_id === endpoint.local_id);
          if (!mapping) continue;
          const button = document.createElement("button"); button.type = "button";
          button.textContent = `${role}: ${endpoint.path} · ${endpoint.name || endpoint.local_id}`;
          button.addEventListener("click", () => {
            if (active()) openGroupFile(group,row,fileLens[endpoint.lens],{kind:"node",id:endpoint.local_id},true);
          }); line.appendChild(button);
        }
        rel("result-links").appendChild(line);
      }
    } catch (error) {
      if (active()) rel("result-status").textContent = error.message;
    }
  }
  for (const name of relationshipFilters) for (const event of ["input","change"]) rel(name)?.addEventListener(event, () => {
    relationshipOffset = 0; clearTraversal(); renderRelationships();
  });
  for (const name of traversalFields) for (const event of ["input","change"]) rel(name)?.addEventListener(event, clearTraversal);
  rel("run")?.addEventListener("click", () => void runTraversal());
  rel("prev")?.addEventListener("click", () => { if (traversalPage && traversalRequest) void runTraversal(Math.max(0,traversalRequest.offset-100)); });
  rel("next")?.addEventListener("click", () => { if (traversalPage && traversalRequest && !rel("next").disabled) void runTraversal(traversalRequest.offset+100); });

  function renderRelationships() {
    if (!relationshipPanel || !relationshipEvidence || !relationshipSummary || !relationshipPage || !relationshipPrev || !relationshipNext) return;
    const data = groupResult?.relationship_evidence;
    const valid = data?.schema === "code-analyzer.relationship-evidence@1" &&
      data.analysis_revision === groupResult?.analysis_revision && Array.isArray(data.records);
    relationshipPanel.hidden = !valid;
    if (!valid) {
      relationshipPanel.open = false;
      relationshipSummary.textContent = relationshipEvidence.textContent = relationshipPage.textContent = "";
      return;
    }
    const filtered = filteredRelationships();
    const total = filtered.length;
    relationshipSummary.textContent = `${total} matching of ${data.records.length} records · ${data.scope_coverage} scope coverage. ` +
      Object.entries(data.summary.kinds).map(([k,v]) => `${k}: ${v}`).join(" · ") +
      ". " + data.limitations.join(" ");
    relationshipPrev.disabled = relationshipOffset === 0;
    relationshipNext.disabled = relationshipOffset + 100 >= total;
    relationshipPage.textContent = `${total ? relationshipOffset + 1 : 0}–${Math.min(total, relationshipOffset + 100)} of ${total}`;
    relationshipEvidence.textContent = relationshipPanel.open ? JSON.stringify(filtered.slice(relationshipOffset, relationshipOffset + 100), null, 2) : "";
  }
  relationshipPanel?.addEventListener("toggle", renderRelationships);
  relationshipPrev?.addEventListener("click", () => { relationshipOffset = Math.max(0, relationshipOffset - 100); renderRelationships(); });
  relationshipNext?.addEventListener("click", () => { if (relationshipOffset + 100 < filteredRelationships().length) relationshipOffset += 100; renderRelationships(); });

  const systemPanel = byId("atlas-system-panel");
  const systemMode = byId("atlas-system-mode");
  const systemHost = byId("atlas-system-host");
  const systemStatus = byId("atlas-system-status");
  const systemRetry = byId("atlas-system-retry");
  const systemDetail = byId("atlas-system-detail");
  const systemEvidence = byId("atlas-system-evidence");
  const systemActions = byId("atlas-system-actions");
  const systemCandidates = byId("atlas-system-candidate-list");
  const systemFilter = byId("atlas-system-filter");
  const systemRecords = byId("atlas-system-records");
  const systemPrev = byId("atlas-system-prev");
  const systemNext = byId("atlas-system-next");
  const systemPage = byId("atlas-system-page");
  let systemAttempt = 0, systemWorkbench = null, systemContext = null, systemSelected = null;
  let systemOffset = 0;
  const fileLens = {cross_file_view: "candidate", ast_graph_view: "syntax", source_sequence_view: "sequence", graph_view: "candidate", control_flow_view: "control"};

  const audit = name => byId(`atlas-audit-${name}`);
  const auditPanel = byId("atlas-snapshot-audit");
  let auditSerial = 0, auditOffset = 0;
  function clearAudit() {
    ++auditSerial;
    auditOffset = 0;
    audit("status").textContent = "Verify the retained snapshot and current graph selection.";
    for (const name of ["metrics", "selection", "page"]) audit(name).textContent = "";
    audit("diagnostics").replaceChildren();
    audit("summary").replaceChildren();
    audit("prev").disabled = audit("next").disabled = true;
    audit("run").disabled = groupResult?.source_index?.state !== "indexed" || !groupResult?.analysis_snapshot;
  }
  async function verifyAudit(offset = 0) {
    const group = groupResult, ctx = systemContext, selected = systemSelected;
    if (!group?.analysis_snapshot || group.source_index?.state !== "indexed") return;
    const serial = ++auditSerial;
    const active = () => serial === auditSerial && groupResult === group && systemContext === ctx && systemSelected === selected;
    const selection = ctx && selected ? {lens:ctx.lens,kind:selected.kind,id:selected.id} : null;
    audit("status").textContent = "Verifying retained snapshot and indexed evidence…";
    audit("run").disabled = audit("prev").disabled = audit("next").disabled = true;
    for (const name of ["metrics", "selection", "page"]) audit(name).textContent = "";
    audit("diagnostics").replaceChildren();
    audit("summary").replaceChildren();
    try {
      const data = await jsonRequest("/api/source-index/group-query", {method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({action:"audit",revision:group.analysis_revision,snapshot_id:group.analysis_snapshot.snapshot_id,
          allow_historical:audit("historical").checked === true,selection,diagnostic_offset:offset,diagnostic_limit:pageSize})});
      if (!active()) return;
      if (data.schema !== "code-analyzer.snapshot-consistency@1" || data.analysis_revision !== group.analysis_revision ||
          data.snapshot_id !== group.analysis_snapshot.snapshot_id || data.status?.revision !== group.analysis_revision ||
          data.index_consistent !== true || !["current","partial","stale"].includes(data.status.state) ||
          (data.status.state !== "current" && audit("historical").checked !== true) ||
          (selection ? !data.selection || ["lens","kind","id"].some(k => data.selection[k] !== selection[k]) : data.selection !== null) ||
          data.diagnostics?.offset !== offset || data.diagnostics?.limit !== pageSize || !Array.isArray(data.diagnostics?.items)) {
        throw new Error("Mismatched snapshot or index audit response");
      }
      const lenses = [["system",group.system_graph],...Object.entries(group.graphs || {})].filter(([,entry])=>entry);
      const expectedDiagnostics = group.files.reduce((n,row)=>n+(row.analysis?.snapshot?.provider_artifact?.diagnostics?.length || 0),0);
      const metrics = data.metrics;
      if (!metrics || Object.keys(metrics.graphs || {}).length !== lenses.length ||
          lenses.some(([lens,entry]) => metrics.graphs[lens]?.nodes !== entry.graph_view.nodes.length ||
            metrics.graphs[lens]?.edges !== entry.graph_view.edges.length) ||
          Object.entries(group.counts).some(([key,count])=>(metrics.files?.[key] || 0) !== count) ||
          metrics.relationship_count !== group.relationship_evidence?.records?.length ||
          metrics.diagnostics?.total !== expectedDiagnostics || data.diagnostics.total !== expectedDiagnostics ||
          (selection && (data.selection.record?.id !== selected.id || data.selection.mapping?.source_id !== ctx.evidence.get(selected.id)?.source_id ||
            (ctx.lens !== "system" && (data.selection.indexed_record?.id !== selected.id || data.selection.indexed_record?.lens !== ctx.lens))))) {
        throw new Error("Audit metrics or selected evidence differ from the displayed group");
      }
      // Navigation is bound to the retained group, never to a span supplied by a query response.
      for (const d of data.diagnostics.items) {
        const row = group.files.find(f => f.source_id === d.source_id && f.path === d.path && f.source_sha256 === d.source_sha256);
        const raw = row?.analysis?.snapshot?.provider_artifact?.diagnostics?.[d.ordinal];
        if (!row || row.status !== d.file_status || !Number.isInteger(d.ordinal) || !raw || raw.code !== d.diagnostic?.code || raw.message !== d.diagnostic?.message)
          throw new Error("Diagnostic does not match retained source evidence");
        const item = document.createElement("div");
        const label = document.createElement("p");
        label.textContent = `${row.path} · ${raw.severity || "unknown"} · ${raw.message}`;
        item.appendChild(label);
        if (row.status === "analyzed" && data.status.state === "current") {
          const btn = document.createElement("button"); btn.type = "button"; btn.textContent = "Inspect retained diagnostic";
          btn.addEventListener("click", () => {
            if (active()) openGroupFile(group,row,null,{kind:"diagnostic",id:d.ordinal},true);
          });
          item.appendChild(btn);
        }
        audit("diagnostics").appendChild(item);
      }
      auditOffset = offset;
      const total = data.diagnostics.total;
      if (!Number.isInteger(total) || total < 0 || data.diagnostics.items.length !== Math.min(pageSize, Math.max(0,total-offset)))
        throw new Error("Invalid diagnostic page coverage");
      audit("page").textContent = total ? `${offset+1}–${offset+data.diagnostics.items.length} / ${total}` : "No parser diagnostics";
      audit("prev").disabled = offset === 0;
      audit("next").disabled = offset+pageSize >= total;
      const counts = document.createElement("p");
      counts.textContent = `${group.files.length} files · ${metrics.relationship_count} normalized relationship records · ${expectedDiagnostics} parser diagnostics`;
      audit("summary").appendChild(counts);
      const labels = {system:"File overview",ast_graph_view:"Detailed AST",source_sequence_view:"Source sequence",graph_view:"ATLAS candidates",control_flow_view:"Control flow"};
      for (const [lens,entry] of lenses) {
        const line = document.createElement("p");
        line.textContent = `${labels[lens] || lens}: ${entry.graph_view.nodes.length} nodes · ${entry.graph_view.edges.length} edges`;
        audit("summary").appendChild(line);
      }
      audit("metrics").textContent = JSON.stringify({metrics:data.metrics,checked_rows:data.checked_rows},null,2);
      audit("selection").textContent = selection ? JSON.stringify(data.selection,null,2) : "No group graph record selected.";
      audit("status").textContent = `Snapshot and index agree · ${data.status.state} evidence · ${data.snapshot_id}. ` +
        (data.status.state === "current" ? "Source revisions checked sequentially." : "Historical or partial; not current repository evidence.");
    } catch (error) {
      if (!active()) return;
      audit("diagnostics").replaceChildren();
      audit("summary").replaceChildren();
      audit("prev").disabled = audit("next").disabled = true;
      for (const name of ["metrics", "selection", "page"]) audit(name).textContent = "";
      audit("status").textContent = `Consistency verification failed: ${error.message}`;
    } finally { if (active()) audit("run").disabled = false; }
  }
  audit("run").addEventListener("click", () => void verifyAudit());
  audit("prev").addEventListener("click", () => void verifyAudit(Math.max(0,auditOffset-pageSize)));
  audit("next").addEventListener("click", () => void verifyAudit(auditOffset+pageSize));
  audit("historical").addEventListener("change",clearAudit);

  const crossPanel = byId("atlas-cross-panel"), crossStatus = byId("atlas-cross-status");
  const crossSearch = byId("atlas-cross-search");
  const crossRecords = byId("atlas-cross-records"), crossDetail = byId("atlas-cross-detail");
  const crossEvidence = byId("atlas-cross-evidence"), crossActions = byId("atlas-cross-actions");
  let crossOffset = 0, crossSelected = null;
  function clearCross() {
    crossPanel.hidden = true;
    crossPanel.open = false;
    crossOffset = 0;
    crossSelected = null;
    crossStatus.replaceChildren();
    crossSearch.value = "";
    crossRecords.replaceChildren();
    crossActions.replaceChildren();
    crossEvidence.textContent = "";
    crossDetail.hidden = true;
  }
  function renderCross() {
    const ctx = systemContext;
    if (!ctx || ctx.lens !== "cross_file_view") return;
    const outcomes = ctx.result.cross_file_candidates.references;
    const match = recordSearch.compile(crossSearch.value);
    const filtered = outcomes.filter(o => (!crossStatus.value || o.status === crossStatus.value) &&
      match({name:o.reference.name,id:o.reference.local_id,kind:o.reference.kind,status:o.status,
        path:o.reference.path,start_line:o.reference.span?.start.line,end_line:o.reference.span?.end.line,
        target:o.targets.map(t => t.path + " " + t.name).join(" ")}));
    const page = filtered.slice(crossOffset,crossOffset+pageSize);
    crossRecords.replaceChildren();
    for (const outcome of page) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = `${outcome.reference.path} · ${outcome.reference.name} · ${outcome.status.replaceAll("_"," ")}`;
      button.addEventListener("click", () => {
        if (systemContext !== ctx) return;
        crossSelected = outcome;
        crossDetail.hidden = false;
        crossEvidence.textContent = JSON.stringify(outcome,null,2);
        crossActions.replaceChildren();
        const endpoints = [["Reference",outcome.reference], ...outcome.targets.map(t => ["Candidate",t]),
          ...(outcome.local_candidates || []).map(t => ["Local candidate",t]),
          ...(outcome.suppressed_remote_candidates || []).map(t => ["Suppressed",t]),
          ...(outcome.incompatible_kind_candidates || []).map(t => ["Kind mismatch",t])];
        for (const [label, endpoint] of endpoints) {
          const file = ctx.files.get(endpoint.source_id);
          if (file?.status !== "analyzed") continue;
          const action = document.createElement("button");
          action.type = "button";
          action.textContent = `${label}: ${endpoint.path} · ${endpoint.name}`;
          action.addEventListener("click", () => {
            if (systemContext !== ctx || crossSelected !== outcome) return;
            const available = file.analysis?.graph_view?.nodes?.some(n => n.id === endpoint.local_id);
            openGroupFile(ctx.result,file,"candidate",available ? {kind:"node",id:endpoint.local_id} : null,true);
          });
          crossActions.appendChild(action);
        }
      });
      crossRecords.appendChild(button);
    }
    byId("atlas-cross-page").textContent = filtered.length ? `${crossOffset+1}–${crossOffset+page.length} / ${filtered.length}` : "0 outcomes";
    byId("atlas-cross-prev").disabled = crossOffset === 0;
    byId("atlas-cross-next").disabled = crossOffset + pageSize >= filtered.length;
  }
  crossSearch.addEventListener("input", () => { crossOffset = 0; crossSelected = null; crossDetail.hidden = true; renderCross(); });
  crossStatus.addEventListener("change", () => { crossOffset = 0; crossSelected = null; crossDetail.hidden = true; renderCross(); });
  byId("atlas-cross-prev").addEventListener("click", () => { crossOffset = Math.max(0,crossOffset-pageSize); renderCross(); });
  byId("atlas-cross-next").addEventListener("click", () => { if (!byId("atlas-cross-next").disabled) { crossOffset += pageSize; renderCross(); } });

  function clearSystemSelection() {
    systemSelected = null;
    clearAudit();
    systemDetail.hidden = true;
    systemEvidence.textContent = "";
    systemActions.replaceChildren();
    systemCandidates.replaceChildren();
  }

  function clearSystem() {
    ++systemAttempt;
    systemContext = null;
    clearCross();
    const previous = systemWorkbench;
    systemWorkbench = null;
    previous?.destroy();
    systemHost.replaceChildren();
    systemHost.hidden = true;
    systemPanel.hidden = true;
    systemRetry.hidden = true;
    systemStatus.textContent = "";
    systemRecords.replaceChildren();
    clearSystemSelection();
    systemOffset = 0;
  }

  function openGroupFile(result, row, lens = null, target = null, verify = false) {
    if (groupResult !== result || !reviewedScope || row.status !== "analyzed" || !result.files.includes(row)) return;
    const selectedGeneration = ++generation;
    clearAnalysis();
    selectedPath = row.path;
    for (const button of groupFiles.querySelectorAll("button")) {
      button.setAttribute("aria-current", String(button.getAttribute("data-source-path") === row.path));
    }
    try {
      displayAnalysis(row.analysis, row.path, row.language, selectedGeneration, lens);
      if (target) {
        const available = target.kind === "node" ? records.nodes.has(target.id) : target.kind === "diagnostic" ? !!records.diagnostics[target.id] : records.edges.has(target.id);
        if (!available) throw new Error("Group record missing from retained source artifact");
        void selectRecord(target.kind, target.id);
      } else if (verify) void verifySelection(null, ++selectionSerial);
    } catch (error) {
      clearAnalysis(); runStatus.textContent = error.message;
    }
  }

  function renderSystemRecords() {
    const ctx = systemContext;
    systemRecords.replaceChildren();
    if (!ctx) return;
    const match = recordSearch.compile(systemFilter.value);
    const entries = ctx.entries.filter(entry => match(entry.searchRecord));
    const page = entries.slice(systemOffset, systemOffset + pageSize);
    for (const entry of page) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = entry.label;
      button.setAttribute("aria-selected", String(systemSelected?.id === entry.record.id));
      button.addEventListener("click", () => {
        if (systemContext !== ctx) return;
        systemWorkbench?.viewer.select(entry.kind, entry.record.id, {emitSelection:false});
        inspectSystemRecord(ctx, entry.kind, entry.record.id);
      });
      systemRecords.appendChild(button);
    }
    systemPage.textContent = entries.length ? `${systemOffset + 1}–${systemOffset + page.length} / ${entries.length} records` : "0 records";
    systemPrev.disabled = systemOffset === 0;
    systemNext.disabled = systemOffset + pageSize >= entries.length;
  }

  function inspectSystemRecord(ctx, kind, id) {
    if (systemContext !== ctx || groupResult !== ctx.result) return;
    const record = (kind === "node" ? ctx.nodes : ctx.edges).get(id);
    const mapping = ctx.evidence.get(id);
    if (!record || !mapping) return;
    clearSystemSelection();
    systemSelected = {kind, id};
    const active = () => systemContext === ctx && groupResult === ctx.result &&
      systemSelected?.kind === kind && systemSelected.id === id;
    const row = ctx.files.get(mapping.source_id);
    const fileSummary = file => file && ({path:file.path, source_id:file.source_id, status:file.status,
      source_sha256:file.source_sha256, error:file.error});
    const detail = {analysis_revision:ctx.result.analysis_revision, complete:ctx.result.complete,
      ...(ctx.cross?.byNode.has(id) ? {reference_outcomes:ctx.cross.byNode.get(id)} : {}),
      membership_current:ctx.result.membership_current, record, mapping, file:fileSummary(row)};
    function button(parent, label, action) {
      const el = document.createElement("button");
      el.type = "button"; el.textContent = label;
      el.addEventListener("click", () => { if (active()) action(); });
      parent.appendChild(el);
    }
    function open(label, m, localKind = null, preferredLens = fileLens[ctx.lens]) {
      const file = ctx.files.get(m?.source_id);
      if (!file || file.status !== "analyzed") return;
      button(systemActions, `${label}: ${file.path}`, () => openGroupFile(ctx.result, file, preferredLens,
        localKind ? {kind:localKind,id:m.local_id} : null, true));
    }
    function openNode(label, nodeId) {
      const m = ctx.evidence.get(nodeId);
      if (m) open(label, m, m.kind === "node" ? "node" : null);
    }
    // Group selection and the file inspector are distinct, but a new group
    // selection must not leave a previous source highlight looking current.
    ++generation;
    selectedPath = null;
    clearAnalysis();
    for (const button of groupFiles.querySelectorAll("button")) button.setAttribute("aria-current", "false");
    if (kind === "node") {
      const localKind = mapping.kind === "node" ? "node" : null;
      open(mapping.kind === "file" ? "Inspect file" : "Locate record", mapping, localKind);
      if (row?.status === "analyzed") openGroupFile(ctx.result, row, fileLens[ctx.lens],
        localKind ? {kind:localKind,id:mapping.local_id} : null, true);
      else runStatus.textContent = "Selected file is unavailable or stale; inspect group status above.";
    } else if (mapping.kind === "file_pair") {
      const detailed = ctx.result.graphs?.graph_view;
      const cross = new Map((detailed?.evidence || []).filter(e => e.kind === "cross_file_edge").map(e => [e.id,e]));
      detail.candidate_count = mapping.candidate_edge_ids.length;
      // Browse every candidate on explicit pages, rather than constructing a
      // large DOM all at once. The artifact and file pair count are unchanged.
      function renderPairPage(start) {
        if (!active()) return;
        systemCandidates.replaceChildren();
        const total = mapping.candidate_edge_ids.length;
        const page = mapping.candidate_edge_ids.slice(start,start+pageSize);
        for (const candidateId of page) {
          const evidence = cross.get(candidateId)?.cross_file_record;
          const pair = document.createElement("div");
          const title = document.createElement("p");
          title.textContent = evidence ? `${evidence.reference.name} → ${evidence.target.name} (${evidence.status})` :
            `Candidate evidence unavailable: ${candidateId}`;
          pair.appendChild(title);
          if (evidence) for (const [label, endpoint] of [["Locate reference",evidence.reference],["Locate declaration",evidence.target]]) {
            const file = ctx.files.get(endpoint.source_id);
            if (file?.status === "analyzed") button(pair, `${label}: ${file.path}`, () =>
              openGroupFile(ctx.result,file,"candidate",{kind:"node",id:endpoint.local_id},true));
          }
          systemCandidates.appendChild(pair);
        }
        if (total > pageSize) {
          const controls = document.createElement("div");
          controls.className = "atlas-actions";
          if (start > 0) button(controls,"Previous candidates",() => renderPairPage(Math.max(0,start-pageSize)));
          addLine(controls,"Candidates",`${start+1}–${start+page.length} / ${total}`);
          if (start+pageSize < total) button(controls,"Next candidates",() => renderPairPage(start+pageSize));
          systemCandidates.appendChild(controls);
        }
      }
      renderPairPage(0);
      open("Inspect source file", {source_id:mapping.file_pair.source_id});
      open("Inspect target file", {source_id:mapping.file_pair.target_id});
    } else {
      // Resolve each endpoint independently, including cross-file candidates.
      detail.source = fileSummary(ctx.files.get(ctx.evidence.get(record.source)?.source_id));
      detail.target = fileSummary(ctx.files.get(ctx.evidence.get(record.target)?.source_id));
      openNode("Locate source endpoint", record.source);
      openNode("Locate target endpoint", record.target);
      if (mapping.kind === "edge") open("Inspect original relationship", mapping, "edge");
    }
    if (kind === "edge") runStatus.textContent = "Choose an endpoint or original relationship above to inspect retained source evidence.";
    systemEvidence.textContent = JSON.stringify(detail, null, 2);
    systemDetail.hidden = false;
    renderSystemRecords();
  }

  async function showSystem(result, lens) {
    clearSystem();
    const cross = lens === "cross_file_view" ? window.CodeAnalyzerCrossFileView?.project(result) : null;
    const entry = lens === "cross_file_view" ? cross : lens === "system" ? result.system_graph : result.graphs?.[lens];
    const view = entry?.graph_view;
    if (!view || !Array.isArray(entry.evidence) || !Array.isArray(view.nodes) || !Array.isArray(view.edges)) return;
    systemPanel.hidden = false;
    systemMode.value = lens;
    const attempt = systemAttempt;
    const files = new Map(result.files.map(row => [row.source_id,row]));
    const nodes = new Map(view.nodes.map(n => [n.id,n]));
    const edges = new Map(view.edges.map(e => [e.id,e]));
    const evidence = new Map(entry.evidence.map(e => [e.id,e]));
    if (view.source_revision !== result.analysis_revision || files.size !== result.files.length ||
        nodes.size !== view.nodes.length || edges.size !== view.edges.length ||
        evidence.size !== entry.evidence.length || evidence.size !== nodes.size + edges.size ||
        [...nodes.keys(),...edges.keys()].some(id => !files.has(evidence.get(id)?.source_id)) ||
        view.edges.some(e => !nodes.has(e.source) || !nodes.has(e.target))) {
      systemStatus.textContent = "Group graph evidence is invalid or belongs to a different analysis revision.";
      return;
    }
    const roots = new Map(entry.evidence.filter(record => record.kind === "file").map(record => [record.source_id,record.id]));
    const entries = [...view.nodes.map(record => ({kind:"node",record})),...view.edges.map(record => ({kind:"edge",record}))];
    for (const item of entries) {
      const path = files.get(evidence.get(item.record.id).source_id).path;
      const endpoints = item.kind === "edge" ? ` · ${nodes.get(item.record.source).label} → ${nodes.get(item.record.target).label}` : "";
      item.label = `${path} · ${item.record.kind} · ${item.record.label || item.record.id}${endpoints}`;
      item.searchRecord = {id:item.record.id,name:item.record.label,kind:item.record.kind,type:item.kind,
        path:files.get(evidence.get(item.record.id).source_id).path,
        status:cross?.byNode.get(item.record.id)?.map(o => o.status).join(" ") ||
          evidence.get(item.record.id)?.cross_file_record?.status || item.record.group,
        source:item.kind === "edge" ? nodes.get(item.record.source)?.label : "",
        target:item.kind === "edge" ? nodes.get(item.record.target)?.label : ""};
    }
    const ctx = systemContext = {result,lens,view,files,nodes,edges,evidence,entries,roots,cross};
    if (cross) {
      crossPanel.hidden = false;
      const all = document.createElement("option");
      all.value = ""; all.textContent = "All outcomes"; crossStatus.appendChild(all);
      for (const status of [...new Set(result.cross_file_candidates.references.map(o => o.status))].sort()) {
        const option = document.createElement("option");
        option.value = status; option.textContent = status.replaceAll("_"," "); crossStatus.appendChild(option);
      }
      renderCross();
    }
    systemFilter.value = "";
    renderSystemRecords();
    const active = () => groupResult === result && systemContext === ctx && attempt === systemAttempt;
    const summary = `${view.nodes.length} nodes · ${view.edges.length} relationships · ${result.complete ? "complete reviewed scope" : "partial analysis"}. ` +
      (lens === "cross_file_view" ? `Cross-file candidates only. ${cross.missing} references lack graph nodes; all outcomes are available below. No verified dependencies. ` : lens === "system" ? "All reviewed file statuses; links are unverified ATLAS candidates only." : lens === "control_flow_view" ? `Provider control flow for ${result.control_flow_coverage?.files_with_model ?? "available"} of ${result.files.length} files; ${result.control_flow_coverage?.partial_models ?? "unknown"} partial models. Membership edges are not transfers. Not runtime execution evidence.` : "Retained file graphs; no verified execution or dependency claims.");
    systemStatus.textContent = summary;
    if (!view.nodes.length) return;
    try {
      const api = await window.CodeAnalyzerSharedGraph.load();
      if (!active()) return;
      systemHost.hidden = false;
      systemWorkbench = api.mountInteractiveGraphWorkbench(systemHost,view,{
        renderMode:"viewport",allowProgressiveRendering:true,edgeAnnotations:true,showEdgeAnnotationControl:true,
        onSelect:event => {
          if (!active() || event.view_id !== view.view_id || event.source_revision !== view.source_revision ||
              event.graph_role !== view.graph_role) return;
          if (event.kind === "node" || event.kind === "edge") inspectSystemRecord(ctx,event.kind,event.id);
        },
      });
      if (systemSelected) systemWorkbench.viewer.select(systemSelected.kind,systemSelected.id,{emitSelection:false});
    } catch (error) {
      if (!active()) return;
      systemWorkbench?.destroy(); systemWorkbench = null;
      systemHost.replaceChildren(); systemHost.hidden = true;
      systemRetry.hidden = false;
      systemStatus.textContent = `${summary} Shared viewer unavailable: ${error.message}. Browse graph records or individual files below.`;
    }
  }

  systemMode.addEventListener("change", () => {
    if (!groupResult) return;
    ++generation;
    selectedPath = null;
    clearAnalysis();
    for (const button of groupFiles.querySelectorAll("button")) button.setAttribute("aria-current", "false");
    runStatus.textContent = "Select a group record to inspect retained file evidence.";
    void showSystem(groupResult,systemMode.value);
  });
  systemRetry.addEventListener("click", () => { if (groupResult) void showSystem(groupResult,systemMode.value); });
  systemFilter.addEventListener("input", () => { systemOffset = 0; renderSystemRecords(); });
  systemPrev.addEventListener("click", () => { systemOffset = Math.max(0,systemOffset-pageSize); renderSystemRecords(); });
  systemNext.addEventListener("click", () => { if (!systemNext.disabled) { systemOffset += pageSize; renderSystemRecords(); } });

  function clearGroup() {
    clearSystem();
    if (groupResult) {
      selectedPath = null;
      clearAnalysis();
    }
    groupResult = null;
    resetExport();
    clearAudit();
    auditPanel.hidden = true;
    audit("historical").checked = false;
    clearTraversal();
    if (rel("historical")) rel("historical").checked = false;
    relationshipOffset = 0;
    renderRelationships();
    groupPanel.hidden = true;
    groupFiles.replaceChildren();
    groupStatus.textContent = "";
    if (groupCandidates) { groupCandidates.hidden = true; groupCandidates.open = false; }
    if (groupCandidateEvidence) groupCandidateEvidence.textContent = "";
    if (mode() !== "single") runStatus.textContent = "Resolve and review the selected scope, then analyze the group.";
  }

  function clearReviewedScope() {
    reviewedScope = null;
    groupAnalyze.disabled = true;
    clearGroup();
  }

  function invalidateScope() {
    ++scopeSerial;
    clearReviewedScope();
    scopeMembers.value = "";
    scopeMembers.hidden = true;
    scopePreview.disabled = mode() === "multiple" && selectedPaths.size === 0;
    scopeStatus.textContent = mode() === "multiple"
      ? `${selectedPaths.size} files selected across all pages. Resolve scope to review.`
      : "Resolve scope to review all eligible sources.";
  }

  function updateScopeControls() {
    const grouped = mode() !== "single";
    scopePanel.hidden = !grouped;
    scopeDirectoryPanel.hidden = !["directory", "recursive"].includes(mode());
    scopeClear.hidden = mode() !== "multiple";
    fileList.setAttribute("aria-multiselectable", String(mode() === "multiple"));
    analyze.disabled = grouped || !selectedPath;
    invalidateScope();
  }

  async function previewScope() {
    const currentMode = mode();
    if (currentMode === "single") return;
    const payload = {mode: currentMode, language: language()};
    if (currentMode === "multiple") payload.paths = Array.from(selectedPaths);
    if (["directory", "recursive"].includes(currentMode)) payload.directory = scopeDirectory.value;
    const serial = ++scopeSerial;
    clearReviewedScope();
    scopeMembers.hidden = true;
    scopeMembers.value = "";
    scopePreview.disabled = true;
    scopeStatus.textContent = "Resolving complete scope…";
    try {
      const result = await jsonRequest("/api/source-scope/resolve", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
      });
      if (serial !== scopeSerial) return;
      if (result.schema !== "code-analyzer.source-scope@1" || result.scope?.mode !== currentMode ||
          result.scope?.language !== payload.language || !Array.isArray(result.files) ||
          result.file_count !== result.files.length || result.content_verified !== false ||
          typeof result.selection_id !== "string" || !result.selection_id ||
          (payload.directory !== undefined && result.scope.directory !== payload.directory) ||
          (payload.paths && (result.files.length !== selectedPaths.size ||
            result.files.some(row => !selectedPaths.has(row.path)))) ||
          new Set(result.files.map(row => row.path)).size !== result.files.length ||
          result.files.some(row => row.language !== payload.language || typeof row.path !== "string")) {
        throw new Error("Invalid or mismatched source scope response");
      }
      reviewedScope = result;
      groupAnalyze.disabled = !result.file_count;
      scopeMembers.value = result.files.map(row => /[\r\n]/.test(row.path) ? JSON.stringify(row.path) : row.path).join("\n");
      scopeMembers.hidden = false;
      scopeStatus.textContent = `${result.file_count} eligible files resolved. Membership only; contents not parsed or verified.`;
    } catch (error) {
      if (serial === scopeSerial) scopeStatus.textContent = error.message;
    } finally {
      if (serial === scopeSerial) scopePreview.disabled = mode() === "multiple" && !selectedPaths.size;
    }
  }

  async function analyzeGroup() {
    if (!reviewedScope || mode() === "single" || groupAnalyze.disabled) return;
    const manifest = reviewedScope;
    const serial = ++scopeSerial;
    const current = ++generation;
    clearGroup();
    clearAnalysis();
    selectedPath = null;
    groupAnalyze.disabled = true;
    scopePreview.disabled = true;
    groupPanel.hidden = false;
    groupStatus.textContent = `Analyzing ${manifest.file_count} files locally…`;
    try {
      const payload = {scope: manifest.scope, selection_id: manifest.selection_id};
      if (groupWorkers?.value) {
        const workers = Number(groupWorkers.value);
        if (!Number.isSafeInteger(workers) || workers < 1) throw new Error("CPU workers must be a positive integer");
        if (workers !== 1) payload.workers = workers;
      }
      if (language() === "atlas") payload.dialect = requestedDialect();
      const result = await jsonRequest("/api/source-scope/analyze", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
      });
      if (serial !== scopeSerial || current !== generation || reviewedScope !== manifest) return;
      if (result.schema !== "code-analyzer.group-analysis@1" ||
          result.manifest?.selection_id !== manifest.selection_id || !Array.isArray(result.files) ||
          result.files.length !== manifest.files.length || !result.counts ||
          result.files.some((row, i) => row.path !== manifest.files[i].path ||
            row.language !== manifest.files[i].language || row.provider_id !== manifest.files[i].provider_id ||
            !["analyzed", "failed", "stale"].includes(row.status) ||
            (row.status === "analyzed" && (row.analysis?.snapshot?.relative_path !== row.path ||
              row.analysis.snapshot.language !== row.language || row.analysis.snapshot.provider_id !== row.provider_id ||
              row.analysis.snapshot.source_sha256 !== row.source_sha256)))) {
        throw new Error("Invalid or mismatched group analysis response");
      }
      const seal = result.analysis_snapshot;
      if (seal && (seal.schema !== "code-analyzer.analysis-snapshot@1" ||
          seal.analysis_revision !== result.analysis_revision || seal.selection_id !== manifest.selection_id ||
          seal.repository_id !== result.repository_id || seal.complete !== result.complete || seal.atomic_snapshot !== false ||
          (result.source_index?.state === "indexed" && result.source_index.snapshot_id !== seal.snapshot_id))) {
        throw new Error("Mismatched analysis snapshot identity");
      }
      groupResult = result;
      resetExport();
      auditPanel.hidden = !seal;
      clearAudit();
      relationshipOffset = 0;
      renderRelationships();
      resetCrossVerify();
      const {analyzed, failed, stale} = result.counts;
      const graph = result.graphs?.ast_graph_view?.graph_view;
      const cross = result.cross_file_candidates;
      const summary = cross?.summary;
      if (groupCandidates) groupCandidates.hidden = !summary;
      const crossStatus = summary
        ? `Cross-file candidates (${cross.coverage} reviewed-scope coverage): ${summary.unique_candidate} unique, ${summary.ambiguous} ambiguous, ` +
          `${summary.unresolved} unresolved, ${summary.partial_candidates} partial matches, ${summary.partial_unresolved} partial unresolved; ` +
          `${summary.candidate_edge_count} candidate edges across ${summary.file_dependency_count} file pairs. ` +
          (cross.policy === "ieee716_1989_explicit_external_candidates@1" ?
            `IEEE GLOBAL/EXTERNAL identity candidates: ${summary.kind_mismatch} kind mismatches, ${summary.local_candidates_present} local matches, ${summary.ineligible} ineligible. Program membership, types and signatures not verified. ` : "") +
          "No verified dependency or execution claims. "
        : (language() === "atlas" ? "Cross-file candidates disabled; configure declaration and reference rules to enable them. " : "");
      groupStatus.textContent = `${analyzed} analyzed · ${failed} failed · ${stale} stale. ` +
        (graph ? `Combined hierarchy: ${graph.nodes.length} nodes, ${graph.edges.length} relationships. ` : "") +
        (result.complete ? "Reviewed scope processed. " : "Partial result; review unavailable or changed files. ") +
        (!result.membership_current ? "Scope membership changed during analysis; resolve again. " : "") +
        (result.source_index?.state === "indexed" ? "Provider evidence indexed locally. " :
          result.source_index?.state === "failed" ? `Source index failed: ${result.source_index.error}. ` : "") +
        (seal ? `Snapshot ${seal.snapshot_id} · ${result.source_index?.state === "indexed" ? "retained locally" : "not persisted"}. ` : "") +
        crossStatus + "Select an analyzed file below to inspect its retained artifact. No atomic snapshot.";
      for (const row of result.files) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = `${row.path} — ${row.status}` + (row.error ? `: ${row.error}` :
          ` (${row.analysis.snapshot.diagnostics.length} diagnostics)`);
        button.disabled = row.status !== "analyzed";
        button.setAttribute("data-source-path", row.path);
        button.setAttribute("aria-current", "false");
        button.addEventListener("click", () => {
          const ctx = systemContext;
          const nodeId = ctx?.result === result && ctx.roots.get(row.source_id);
          if (nodeId) {
            systemWorkbench?.viewer.select("node", nodeId, {emitSelection:false});
            inspectSystemRecord(ctx,"node",nodeId);
          } else openGroupFile(result, row);
        });
        groupFiles.appendChild(button);
      }
      if (result.system_graph) {
        for (const option of systemMode.querySelectorAll("option")) {
          option.disabled = option.value === "cross_file_view" ? !result.cross_file_candidates : option.value !== "system" && !result.graphs?.[option.value];
        }
        void showSystem(result, "system");
      }
    } catch (error) {
      if (serial === scopeSerial && current === generation) groupStatus.textContent = error.message;
    } finally {
      if (serial === scopeSerial && reviewedScope === manifest) {
        groupAnalyze.disabled = false;
        scopePreview.disabled = false;
      }
    }
  }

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
    edgeEndpoints.replaceChildren();
    graphRetry.hidden = true;
    graphStatus.textContent = "Analyze a file to visualize its graph.";
  }

  function clearAnalysis() {
    ++selectionSerial;
    sourceView = null;
    sourceOffsets = [];
    sourceStale = false;
    records = null;
    selection = null;
    rows.clear();
    clearExcerpt();
    sourceText.value = "";
    sourceText.hidden = true;
    sourceLocate.disabled = sourceVerify.disabled = true;
    sourceMatches.replaceChildren();
    sourceStatus.textContent = "Analyze a file to inspect its source.";
    snapshot = null;
    graphView = candidateView = syntaxView = sequenceView = controlView = null;
    semanticViews = {};
    tableItems = [];
    graphMode.value = language() === "python" ? "syntax" : "candidate";
    updateLensOptions();
    clearGraph();
    nodeList.replaceChildren();
    nodeDetail.replaceChildren();
    overview.replaceChildren();
    coveragePanel.hidden = true;
    coverageDetail.textContent = "";
    diagnostics.textContent = "No analysis yet.";
  }

  async function showGraph(data, view, current) {
    clearGraph();
    const attempt = graphAttempt;
    const active = () => current === generation && attempt === graphAttempt &&
      snapshot === data && graphView === view && selectedPath === data.relative_path;
    const owner = controlLens() ? data.provider_artifact?.control_flow : treeLens() ? data.provider_artifact?.structural_ast : data.provider_artifact?.graph;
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
      graphHost.hidden = false;
      graphWorkbench = api.mountInteractiveGraphWorkbench(graphHost, view, {
        renderMode: "viewport", allowProgressiveRendering: true,
        edgeAnnotations: true, showEdgeAnnotationControl: true,
        onSelect: event => {
          if (!active() || event.view_id !== view.view_id ||
              event.source_revision !== view.source_revision || event.graph_role !== view.graph_role) return;
          if (event.kind === "node" || event.kind === "edge") {
            void selectRecord(event.kind, event.id, false);
          }
        },
        onViewportChange: frame => {
          if (active() && !frame.selection && selection && selection.kind !== "diagnostic" && graphWorkbench) {
            clearSelection();
          }
        },
      });
      if (selection) {
        if (selection.kind !== "diagnostic") graphWorkbench.viewer.select(selection.kind, selection.id, {emitSelection:false});
        renderEvidence();
      }
      graphStatus.textContent = controlLens() ? `${view.nodes.length} nodes · ${view.edges.length} transfers · ${owner.analysis_kind} model; ${owner.coverage.replaceAll("_", " ")}. Not observed execution. ${owner.limitations.join("; ")}` : `${view.nodes.length} nodes · ${view.edges.length} relationships · complete selected single-file lens. ${sequenceLens() ? "Statement source order only (nonstatement syntax is in Detailed AST)" : treeLens() ? "Structural containment only" : "Candidate evidence only"}; not execution flow.`;
    } catch (error) {
      if (!active()) return;
      clearGraph();
      graphStatus.textContent = `Shared graph unavailable: ${error.message}. The structural table remains available.`;
      graphRetry.hidden = false;
      if (selection) renderEvidence();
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
      button.setAttribute("aria-selected", String(mode() === "multiple" ? selectedPaths.has(path) : path === selectedPath));
      button.disabled = !["single", "multiple"].includes(mode());
      button.textContent = path;
      button.addEventListener("click", () => {
        if (mode() === "multiple") {
          if (selectedPaths.has(path)) selectedPaths.delete(path);
          else selectedPaths.add(path);
          button.setAttribute("aria-selected", String(selectedPaths.has(path)));
          invalidateScope();
          return;
        }
        if (mode() !== "single") return;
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
    fileStatus.textContent = `${data.total} ${languageLabel()} files in ${data.repository}; showing ${entries.length}.`;
    pageLabel.textContent = data.total ? `${data.offset + 1}–${data.offset + entries.length} / ${data.total}` : "0 files";
    prev.disabled = data.offset <= 0;
    next.disabled = !data.has_more;
  }

  async function loadFiles(newOffset = 0) {
    const current = ++generation;
    offset = newOffset;
    if (mode() !== "single") invalidateScope();
    selectedPath = null;
    analyze.disabled = true;
    prev.disabled = true;
    next.disabled = true;
    fileList.replaceChildren();
    clearAnalysis();
    runStatus.textContent = mode() === "single" ? `Select a ${languageLabel()} source file to run its parser.`
      : "Resolve and review the selected scope, then analyze the group.";
    fileStatus.textContent = `Finding ${languageLabel()} sources…`;
    try {
      const params = new URLSearchParams({offset: String(offset), limit: String(pageSize), q: filter.value.trim()});
      const data = await jsonRequest(`${apiPrefix()}/files?${params}`);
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

  // Parser offsets are Unicode code points in original decoded text. Textarea
  // selection uses UTF-16 and normalizes CRLF / CR to LF. Keep every boundary.
  function prepareSource(data) {
    const view = data.source_view;
    if (!view || view.relative_path !== snapshot.relative_path ||
        view.source_sha256 !== snapshot.source_sha256 || typeof view.text !== "string") {
      throw new Error("Source evidence does not match the analysis revision");
    }
    sourceView = view;
    sourceOffsets = [0];
    let length = 0, previousCR = false;
    for (const char of view.text) {
      if (!(previousCR && char === "\n")) length += char.length;
      sourceOffsets.push(length);
      previousCR = char === "\r";
    }
    sourceText.value = view.text.replace(/\r\n?/g, "\n");
    sourceText.hidden = false;
    sourceLocate.disabled = sourceVerify.disabled = false;
    sourceStatus.textContent = `Analyzed snapshot · ${view.encoding} · ${view.relative_path}. Select a record or locate a source selection.`;
    prepareRecords();
  }

  function prepareRecords() {
    const artifact = snapshot.provider_artifact;
    const flow = controlLens() && artifact.control_flow;
    const syntax = !flow && treeLens() && syntaxView && artifact.structural_ast;
    const original = flow ? flow.nodes : syntax ? artifact.structural_ast.nodes : artifact.graph.nodes;
    const byNode = new Map(original.map(n => [n.id, n]));
    const activeNodes = semanticLens() ? graphView.nodes.map(n => byNode.get(n.id)) :
      sequenceLens() ? sequenceView.nodes.map(n => byNode.get(n.id)) : original;
    if (activeNodes.some(n => !n)) throw new Error("Graph record missing from syntax artifact");
    const activeEdges = flow ? flow.edges : syntax ? graphView.edges.map(e => ({...e, relationship: e.kind,
      evidence: sequenceLens() ? "adjacent statement starts in textual source order; not execution flow" : "parent-linked syntax hierarchy; not execution flow"})) : artifact.graph.edges;
    tableItems = (flow || syntax) ? activeNodes.map((n, index) => ({id:n.id, name:n.name, kind:n.kind, order:index+1,
      start_line:recordSpan(n)?.start.line, end_line:recordSpan(n)?.end.line, parent_id:n.parent_id,
      confidence:n.status})) : snapshot.items;
    records = {
      nodes: new Map(activeNodes.map(n => [n.id, n])),
      children: activeNodes.reduce((index, n) => {
        if (n.parent_id) {
          if (!index.has(n.parent_id)) index.set(n.parent_id, []);
          index.get(n.parent_id).push(n);
        }
        return index;
      }, new Map()),
      edges: new Map(activeEdges.map(e => [e.id, e])),
      relationships: activeEdges.reduce((index, edge) => {
        for (const [id, direction] of [[edge.source, "outgoing"], [edge.target, "incoming"]]) {
          if (!index.has(id)) index.set(id, []);
          index.get(id).push({edge, direction});
        }
        return index;
      }, new Map()),
      statements: new Map((artifact.statements || []).map(n => [n.id, n])),
      candidates: new Map([...(artifact.symbols || []).map(n => [n.symbol_id, n]),
        ...(artifact.references || []).map(n => [n.reference_id, n])]),
      scopes: new Map((artifact.scopes || []).map(n => [n.id, n])),
      flowRegions: new Map((flow?.regions || []).map(n => [n.id, n])),
      syntaxAnchors: new Map((flow ? artifact.structural_ast.nodes : []).map(n => [n.id, n])),
      diagnostics: artifact.diagnostics || [],
    };
  }

  function recordSpan(record) {
    return record && Object.prototype.hasOwnProperty.call(record, "navigation_span") ? record.navigation_span : record?.span;
  }

  function bounds(span) {
    const a = span?.start?.offset, b = span?.end?.offset;
    if (!Number.isInteger(a) || !Number.isInteger(b) || a < 0 || b < a || b >= sourceOffsets.length) return null;
    return [sourceOffsets[a], sourceOffsets[b]];
  }

  function clearExcerpt() {
    sourceExcerpt.textContent = "";
    sourceExcerpt.hidden = true;
  }

  function highlight(span) {
    const range = bounds(span);
    if (!range) {
      sourceStatus.textContent = "Revision verified; selected record has no valid source span.";
      return;
    }
    sourceText.setSelectionRange(...range);
    sourceExcerpt.textContent = sourceText.value.slice(...range);
    sourceExcerpt.hidden = range[0] === range[1];
    // Reveal the selected line without moving focus away from the graph.
    const lineHeight = parseFloat(window.getComputedStyle?.(sourceText)?.lineHeight);
    if (Number.isFinite(lineHeight)) sourceText.scrollTop = Math.max(0, (span.start.line - 2) * lineHeight);
    sourceStatus.textContent = `Revision verified · ${sourceView.relative_path} · line ${span.start.line}, column ${span.start.column} to line ${span.end.line}, column ${span.end.column} (exclusive).`;
  }

  function rowId() {
    if (!selection || selection.kind === "diagnostic") return null;
    return selection.nodeId;
  }

  function updateRows() {
    for (const [id, row] of rows) row.setAttribute("aria-selected", String(id === rowId()));
  }

  function clearSelection() {
    ++selectionSerial;
    selection = null;
    nodeDetail.replaceChildren();
    graphDetail.hidden = true;
    graphEvidence.textContent = "";
    edgeEndpoints.replaceChildren();
    sourceMatches.replaceChildren();
    clearExcerpt();
    sourceText.setSelectionRange(0, 0);
    updateRows();
    if (sourceView && !sourceStale) sourceStatus.textContent = "Analyzed snapshot. Select a record to verify and locate its source.";
  }

  function renderEvidence() {
    if (!selection || !records) return;
    const {kind, id, nodeId} = selection;
    const node = records.nodes.get(nodeId);
    const nodeEvidence = record => {
      const candidate = records.candidates.get(record?.id);
      return {record, statement_text: records.statements.get(record?.statement_id)?.text,
        ...(controlLens() ? {region: records.flowRegions.get(record?.region_id), syntax_anchor: records.syntaxAnchors.get(record?.syntax_id)} : {}),
        ...(candidate ? {candidate_detail: candidate, scope: records.scopes.get(candidate.scope_id),
          body_scope: records.scopes.get(candidate.body_scope_id)} : {})};
    };
    let detail;
    edgeEndpoints.replaceChildren();
    if (kind === "edge") {
      const record = records.edges.get(id);
      detail = {record, source: nodeEvidence(records.nodes.get(record.source)), target: nodeEvidence(records.nodes.get(record.target)),
        ...(controlLens() ? {syntax_evidence: record.syntax_ids.map(id => records.syntaxAnchors.get(id))} : {})};
      for (const [label, endpoint] of [["Source", record.source], ["Target", record.target]]) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = `Locate ${label.toLowerCase()} endpoint`;
        const owner = snapshot;
        button.addEventListener("click", () => {
          if (snapshot === owner && selection?.kind === "edge" && selection.id === id) void selectRecord("edge", id, false, endpoint);
        });
        edgeEndpoints.appendChild(button);
      }
    } else if (kind === "diagnostic") detail = {diagnostic: records.diagnostics[id]};
    else detail = nodeEvidence(node);
    graphEvidence.textContent = JSON.stringify({relative_path: snapshot.relative_path,
      source_sha256: snapshot.source_sha256, ...detail}, null, 2);
    graphDetail.hidden = false;
    nodeDetail.replaceChildren();
    if (node) {
      const summary = document.createElement("div");
      summary.className = "atlas-overview-list";
      addLine(summary, "File", snapshot.relative_path);
      addLine(summary, "Kind", node.kind);
      addLine(summary, "Name", node.name || node.id);
      addLine(summary, "Record", node.id);
      addLine(summary, "Interpretation", controlLens() ? `${snapshot.provider_artifact.control_flow.analysis_kind} model; not observed execution` : snapshot.language === "python" ? "Native syntax; no execution claims" : "unverified");
      if (node.span_quality) addLine(summary, "Source span quality", node.span_quality);
      const candidate = records.candidates.get(node.id);
      if (candidate) {
        addLine(summary, "Candidate kind", candidate.kind || candidate.kind_hint || "untyped");
        if (candidate.scope_id) addLine(summary, "Candidate scope", candidate.scope_id);
        if (candidate.resolution) addLine(summary, "Candidate resolution", candidate.resolution);
        if (candidate.resolution_basis) addLine(summary, "Resolution basis", candidate.resolution_basis);
      }
      nodeDetail.appendChild(summary);
      const related = records.relationships.get(node.id) || [];
      if (related.length) {
        const panel = document.createElement("details");
        const heading = document.createElement("summary");
        const incoming = related.filter(r => r.direction === "incoming").length;
        heading.textContent = `Relationships · ${incoming} incoming · ${related.length - incoming} outgoing`;
        panel.appendChild(heading);
        const owner = snapshot, ownerView = graphView;
        for (const {edge, direction} of related) {
          const otherId = direction === "incoming" ? edge.source : edge.target;
          const other = records.nodes.get(otherId);
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = `${direction} · ${edge.relationship || edge.kind || "relationship"} · ${other?.name || otherId}`;
          button.addEventListener("click", () => {
            if (snapshot === owner && graphView === ownerView) void selectRecord("edge", edge.id);
          });
          panel.appendChild(button);
        }
        nodeDetail.appendChild(panel);
      }
      if (treeLens() && !sequenceLens() && !controlLens() && !semanticLens()) {
        const navigation = document.createElement("div");
        navigation.className = "atlas-overview-list";
        const owner = snapshot, ownerView = graphView;
        const addTarget = (label, target) => {
          if (!target || !records.nodes.has(target.id)) return;
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = label + ": " + (target.name || target.kind) +
            (target.field ? ` · ${target.field}${Number.isInteger(target.field_index) ? `[${target.field_index}]` : ""}` : "");
          button.addEventListener("click", () => {
            if (snapshot === owner && graphView === ownerView) void selectRecord("node", target.id);
          });
          navigation.appendChild(button);
        };
        if (snapshot.language === "atlas" && snapshot.provider_artifact?.standard_typed_ast) {
          const exportButton = document.createElement("button");
          exportButton.type = "button";
          exportButton.textContent = "Export subtree JSON";
          exportButton.addEventListener("click", () => {
            if (snapshot !== owner || graphView !== ownerView) return;
            const selected = new Set(), pending = [node.id];
            while (pending.length) {
              const id = pending.pop();
              if (selected.has(id)) return;
              selected.add(id);
              for (const child of records.children.get(id) || []) pending.push(child.id);
            }
            const payload = {schema:"code-analyzer.atlas.ieee716-1995.subtree@1",
              root_id:node.id, original_parent_id:node.parent_id || null,
              source_sha256:owner.source_sha256, relative_path:owner.relative_path,
              span:node.span, nodes:[...records.nodes.values()].filter(n => selected.has(n.id))
                .map(n => n.id === node.id ? {...n, parent_id:null} : n)};
            const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], {type:"application/json"}));
            const link = document.createElement("a");
            link.href = url;
            link.download = "atlas-subtree.json";
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
          });
          navigation.appendChild(exportButton);
        }
        addTarget("Parent", records.nodes.get(node.parent_id));
        for (const child of records.children.get(node.id) || []) addTarget("Child", child);
        if (navigation.childElementCount) nodeDetail.appendChild(navigation);
      }
    }
    // Reveal the selected row even when it lies on another result page.
    if (nodeId && tableItems.some(item => item.id === nodeId)) {
      let matches = nodeMatches();
      let index = matches.findIndex(item => item.id === nodeId);
      if (index < 0 && nodeFilter.value) {
        nodeFilter.value = "";
        matches = nodeMatches();
        index = matches.findIndex(item => item.id === nodeId);
      }
      if (index >= 0 && (index < nodeOffset || index >= nodeOffset + pageSize || !rows.has(nodeId))) {
        nodeOffset = Math.floor(index / pageSize) * pageSize;
        showNodes();
      }
    }
    updateRows();
    const row = rows.get(nodeId);
    // Scroll only the table, not the entire page away from the selected graph.
    if (row && row.getBoundingClientRect && nodeList.getBoundingClientRect) {
      const item = row.getBoundingClientRect(), viewport = nodeList.getBoundingClientRect();
      if (item.top < viewport.top) nodeList.scrollTop += item.top - viewport.top;
      else if (item.bottom > viewport.bottom) nodeList.scrollTop += item.bottom - viewport.bottom;
    }
  }

  async function verifySelection(span, serial) {
    const owner = snapshot, view = sourceView, current = generation;
    const active = () => serial === selectionSerial && owner === snapshot && view === sourceView && current === generation;
    if (!view || sourceStale) return;
    sourceStatus.textContent = "Verifying source revision…";
    clearExcerpt();
    sourceText.setSelectionRange(0, 0);
    try {
      const data = await jsonRequest(`${apiPrefix()}/verify-source`, {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({path:view.relative_path, source_sha256:view.source_sha256}),
      });
      if (!active()) return;
      if (data.relative_path !== view.relative_path || data.source_sha256 !== view.source_sha256) throw new Error("Mismatched source revision response");
      if (span) highlight(span);
      else sourceStatus.textContent = selection ? "Source revision verified; selected record has no independent source span." : "Source revision verified. Select a record to locate its source.";
    } catch (error) {
      if (!active()) return;
      // Fail closed even for transport failures: old evidence remains a labeled
      // snapshot, not a claimed location in the current file. Reanalysis recovers.
      sourceStale = true;
      sourceLocate.disabled = sourceVerify.disabled = true;
      sourceMatches.replaceChildren();
      sourceText.hidden = true;
      sourceStatus.textContent = `Source verification failed: ${error.message}. Existing results are historical; analyze again to navigate.`;
      runStatus.textContent = "Source revision unverified. Graph, table and diagnostics are historical analysis results; analyze again.";
    }
  }

  async function selectRecord(kind, id, syncGraph = true, endpoint = null) {
    if (!records || !snapshot) return;
    const record = kind === "node" ? records.nodes.get(id) : kind === "edge" ? records.edges.get(id) : records.diagnostics[id];
    if (!record) return;
    const nodeId = kind === "node" ? id : kind === "edge" ? (endpoint || record.source) : null;
    const span = nodeId ? recordSpan(records.nodes.get(nodeId)) : record.span;
    selection = {kind, id, nodeId, span};
    const serial = ++selectionSerial;
    if (syncGraph && kind !== "diagnostic") graphWorkbench?.viewer.select(kind, id, {emitSelection:false});
    if (kind === "diagnostic") graphWorkbench?.viewer.overview();
    sourceMatches.replaceChildren();
    renderEvidence();
    await verifySelection(span, serial);
  }

  function locateSource() {
    if (!records || sourceStale) return;
    const start = sourceText.selectionStart, end = sourceText.selectionEnd;
    const owner = snapshot, ownerView = graphView;
    ++selectionSerial;
    clearExcerpt();
    sourceStatus.textContent = "Choose a matching record to verify its source revision.";
    sourceMatches.replaceChildren();
    const overlaps = span => {
      const range = bounds(span);
      if (!range) return false;
      return start === end ? (range[0] <= start && start < range[1]) ||
        (range[0] === range[1] && start === range[0]) : range[0] < end && range[1] > start;
    };
    const active = [...records.nodes.values()];
    const ast = snapshot.provider_artifact?.structural_ast?.nodes || [];
    const candidates = new Map(active.filter(n => overlaps(recordSpan(n))).map(n => [n.id, {node:n, ast:false}]));
    // Include detailed syntax absent from the selected relationship lens.
    if (snapshot.language === "atlas" && snapshot.provider_artifact?.standard_typed_ast) {
      for (const node of ast) {
        if (!candidates.has(node.id) && overlaps(recordSpan(node))) candidates.set(node.id, {node, ast:true});
      }
    }
    const comments = (snapshot.provider_artifact?.standard_comment_records?.records || []).filter(c => overlaps(c.span));
    const matches = [...candidates.values()].sort((a,b) => {
      const x = bounds(recordSpan(a.node)), y = bounds(recordSpan(b.node));
      return (x[1]-x[0]) - (y[1]-y[0]) || x[0]-y[0];
    });
    if (matches.length === 1 && !matches[0].ast && !comments.length) {
      void selectRecord("node", matches[0].node.id);
      return;
    }
    const note = document.createElement("span");
    note.textContent = matches.length || comments.length ? "Matching source records, smallest spans first:" : "No matching source records.";
    sourceMatches.appendChild(note);
    for (const {node, ast: detailed} of matches) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = `${node.kind}: ${node.name || node.id}${detailed ? " · Detailed AST" : ""}`;
      button.addEventListener("click", () => {
        if (snapshot !== owner || graphView !== ownerView || sourceStale) return;
        if (detailed) {
          graphMode.value = "syntax";
          graphMode.dispatchEvent(new Event("change"));
        }
        void selectRecord("node", node.id);
      });
      sourceMatches.appendChild(button);
    }
    for (const comment of comments) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = `${comment.kind} · line ${comment.span.start.line}`;
      button.addEventListener("click", () => {
        if (snapshot !== owner || graphView !== ownerView || sourceStale) return;
        clearSelection();
        void verifySelection(comment.span, ++selectionSerial);
      });
      sourceMatches.appendChild(button);
    }
  }

  function showNodes() {
    const data = snapshot, ownerView = graphView;
    nodeList.replaceChildren();
    rows.clear();
    if (!data) return;
    const page = recordSearch.page(nodeMatches(), nodeOffset, pageSize);
    nodeOffset = page.start;
    const entries = page.items;
    byId("atlas-node-page").textContent = page.total ? `${page.start+1}–${page.start+entries.length} / ${page.total} records` : "0 records";
    byId("atlas-node-prev").disabled = nodeOffset === 0;
    byId("atlas-node-next").disabled = nodeOffset + pageSize >= page.total;
    const table = document.createElement("table");
    table.className = "atlas-node-table";
    const head = document.createElement("thead");
    const heading = document.createElement("tr");
    for (const col of ["Line(s)", ...(sequenceLens() ? ["Order"] : []), "Kind", "Name", treeLens() ? "Status" : "Confidence", ...(treeLens() ? ["ID", controlLens() ? "Region" : "Parent"] : [])]) {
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
      link.textContent = node.start_line == null ? "—" : node.start_line === node.end_line ? String(node.start_line) : `${node.start_line}–${node.end_line}`;
      link.title = "Inspect syntax or structural record";
      link.addEventListener("click", () => {
        if (snapshot === data && graphView === ownerView) void selectRecord("node", node.id);
      });
      row.setAttribute("aria-selected", String(node.id === rowId()));
      rows.set(node.id, row);
      linkCell.appendChild(link);
      row.appendChild(linkCell);
      for (const value of [...(sequenceLens() ? [node.order] : []), node.kind, node.name, node.confidence, ...(treeLens() ? [node.id, node.parent_id || "—"] : [])]) {
        const cell = document.createElement("td");
        cell.textContent = String(value ?? "");
        row.appendChild(cell);
      }
      body.appendChild(row);
    }
    table.appendChild(body);
    nodeList.appendChild(table);
  }

  function requestedDialect() {
    const raw = dialectOptions.value.trim();
    let settings = {};
    if (raw) {
      settings = JSON.parse(raw);
      if (!settings || typeof settings !== "object" || Array.isArray(settings)) {
        throw new Error("Advanced parser settings must be a JSON object");
      }
      if (Object.prototype.hasOwnProperty.call(settings, "profile")) {
        throw new Error("Use the dialect selector to choose the profile");
      }
    }
    if (dialectProfile.selectedOptions?.[0]?.dataset?.standardProfile === "true") {
      if (Object.keys(settings).some(key => key !== "strict")) {
        throw new Error("A standard profile permits only strict in advanced settings; select a generic profile for custom rules");
      }
      if (symbolProfile?.value === "illustrative") {
        throw new Error("Select explicit rules only before using a standard profile; illustrative symbols are not standard rules");
      }
      return {...settings, profile: dialectProfile.value};
    }
    if (symbolProfile?.value === "illustrative") {
      const rules = settings.symbols;
      if (rules !== undefined && (!rules || typeof rules !== "object" || Array.isArray(rules))) {
        throw new Error("Symbol settings must be a JSON object");
      }
      if (rules?.profile && rules.profile !== "illustrative") {
        throw new Error("Choose explicit rules only or remove the conflicting symbol profile in advanced settings");
      }
      settings.symbols = {...rules, profile: "illustrative"};
    }
    return {...settings, profile: dialectProfile.value || "dollar"};
  }

  function dialectChanged() {
    // Invalidate pending analysis, graph loading and source verification even
    // if the file remains the same. Results belong to the previous settings.
    if (language() !== "atlas") return;
    if (mode() !== "single") { invalidateScope(); return; }
    if (!selectedPath) return;
    ++generation;
    clearAnalysis();
    analyze.disabled = false;
    runStatus.textContent = "Parser settings changed. Analyze the selected file again.";
  }

  function displayAnalysis(data, requestedPath, requestedLanguage, current, preferredLens = null) {
    if (data.snapshot?.language !== requestedLanguage || data.snapshot.relative_path !== requestedPath) {
      throw new Error("Provider returned a mismatched source");
    }
    snapshot = data.snapshot;
    candidateView = data.graph_view;
    syntaxView = data.ast_graph_view;
    sequenceView = data.source_sequence_view;
    controlView = data.control_flow_view;
    semanticViews = data.semantic_graph_views || {};
    const flow = snapshot.provider_artifact?.control_flow;
    if (Boolean(controlView) !== Boolean(flow) || (flow && (flow.schema !== "code-analyzer.control-flow@1" ||
        flow.source_revision !== syntaxView?.source_revision || flow.analysis_revision !== controlView.source_revision)))
      throw new Error("Control flow artifact does not match the analysis revision");
    const views = {syntax:syntaxView, candidate:candidateView, sequence:sequenceView, control:controlView,
      ...Object.fromEntries(Object.entries(semanticViews).map(([key, value]) => ["semantic-" + key, value]))};
    const is1995 = data.snapshot.provider_artifact?.configuration?.standard_profile?.id === "ieee-716-1995";
    const initialLens = preferredLens && views[preferredLens] ? preferredLens :
      requestedLanguage === "python" || is1995 ? "syntax" : "candidate";
    graphView = views[initialLens];
    graphMode.value = initialLens;
    updateLensOptions();
    prepareSource(data);
    const summary = document.createElement("div");
    summary.className = "atlas-overview-list";
    addLine(summary, "Provider", snapshot.provider_id);
    addLine(summary, "Items", snapshot.items.length);
    if (sequenceView) addLine(summary, "Statements in source sequence", sequenceView.nodes.length);
    addLine(summary, "Control flow", flow ? `${flow.analysis_kind}; ${flow.coverage}` : "Not supplied by this provider");
    addLine(summary, "Source SHA-256", snapshot.source_sha256.slice(0, 16) + "…");
    const artifact = snapshot.provider_artifact;
    const graphVerification = artifact?.standard_graph_verification;
    if (graphVerification) addLine(summary, "Graph integrity", `${graphVerification.status} · ${graphVerification.issues.length} issues`);
    const semanticVerification = artifact?.standard_semantic_verification;
    if (semanticVerification) addLine(summary, "Semantic evidence", `${semanticVerification.status} · ${semanticVerification.issues.length} integrity issues`);
    const verification = artifact?.standard_ast_verification;
    if (verification) addLine(summary, "AST structure", `${verification.status} · ${verification.node_count} nodes · ${verification.issues.length} issues`);
    const coverage = artifact?.coverage;
    const configuration = artifact?.configuration;
    if (coverage && configuration) {
      if (configuration.standard_profile) {
        addLine(summary, "Standard target", configuration.standard_profile.reference);
        if (artifact.standard_coverage_ledger) {
          const ledger = artifact.standard_coverage_ledger;
          addLine(summary, "Standards coverage ledger", `${ledger.summary.partial_rows} partial; ${ledger.summary.pending_rows} pending; no production conformance established`);
          addLine(summary, "Acceptance basis", "Independently reviewed standard-derived fixtures; proprietary source files not required");
        }
        addLine(summary, "Standard boundary head candidates", artifact.standard_boundary_observations?.length ?? 0);
        if (artifact.standard_outer_grammar) {
          addLine(summary, "Outer grammar", "Partial; body productions pending");
          addLine(summary, "Recognized program/module units", artifact.standard_outer_grammar.units.length);
          addLine(summary, "Paired unit boundaries", artifact.standard_outer_grammar.units.filter(u => u.status === "paired_boundaries_body_pending").length);
        }
        if (artifact.standard_control_grammar) {
          addLine(summary, "Procedure/control grammar", "Partial envelope pairing; not a CFG");
          addLine(summary, "Procedure/control blocks", artifact.standard_control_grammar.blocks.length);
          addLine(summary, "Paired control envelopes", artifact.standard_control_grammar.blocks.filter(b => b.status === "paired_envelopes_body_pending").length);
        }
        if (artifact.standard_symbol_evidence) {
          const evidence = artifact.standard_symbol_evidence;
          addLine(summary, "Standard symbol evidence", "Partial declaration and scope analysis; not type validation");
          addLine(summary, "Standard declaration candidates", evidence.symbols.length);
          addLine(summary, "Direct named-type references", evidence.references.length);
          addLine(summary, "External identity candidates", evidence.external_links.length);
        }
        if (artifact.standard_transfer_evidence) {
          addLine(summary, "Standard transfer candidates", artifact.standard_transfer_evidence.transfers.length);
          addLine(summary, "Standard dependency candidates", artifact.standard_transfer_evidence.dependencies.length);
        }
        if (artifact.standard_operation_evidence) {
          const evidence = artifact.standard_operation_evidence;
          addLine(summary, "Standard operations", "Partial envelopes; hardware and timing semantics unverified");
          addLine(summary, "Signal, timing and macro candidates", evidence.statements.length);
          addLine(summary, "DO timing envelopes", evidence.timing_blocks.length);
        }
      }
      addLine(summary, "Terminators", coverage.configured_terminators.join(" "));
      addLine(summary, "Terminated statements", `${coverage.terminated_statement_count} / ${coverage.statement_count}`);
      addLine(summary, "Operation candidates", coverage.operation_candidate_count);
      if (artifact.summary?.candidate_scope_count !== undefined) {
        addLine(summary, "Candidate scopes", artifact.summary.candidate_scope_count);
        addLine(summary, "Declaration candidates", artifact.summary.symbol_candidate_count);
        addLine(summary, "Reference candidates", artifact.summary.reference_candidate_count);
        addLine(summary, "Unresolved references", artifact.summary.unresolved_reference_count);
        addLine(summary, "Ambiguous references", artifact.summary.ambiguous_reference_count);
      }
      coverageDetail.textContent = JSON.stringify({configuration, coverage, grammar_register:artifact.grammar_register, standard_graph_verification:artifact.standard_graph_verification, standard_semantic_verification:artifact.standard_semantic_verification, standard_ast_verification:artifact.standard_ast_verification, standard_coverage_ledger:artifact.standard_coverage_ledger, standard_boundary_observations:artifact.standard_boundary_observations, standard_outer_grammar:artifact.standard_outer_grammar, standard_control_grammar:artifact.standard_control_grammar, standard_symbol_evidence:artifact.standard_symbol_evidence, standard_operation_evidence:artifact.standard_operation_evidence, standard_transfer_evidence:artifact.standard_transfer_evidence}, null, 2);
      coveragePanel.hidden = false;
    }
    if (artifact?.structural_ast && requestedLanguage === "atlas") {
      const stats = artifact.structural_ast.summary;
      addLine(summary, "Detailed AST nodes", stats.node_count);
      if (stats.standard_envelope_count !== undefined) {
        addLine(summary, "AST basis", artifact.structural_ast.basis);
        addLine(summary, "Standard envelopes", stats.standard_envelope_count);
        for (const [status, count] of Object.entries(stats.standard_envelope_statuses)) {
          addLine(summary, `Envelope: ${status}`, count);
        }
      } else {
        addLine(summary, "Paired block candidates", stats.complete_block_candidates);
        addLine(summary, "Unclosed block candidates", stats.incomplete_block_candidates);
        addLine(summary, "Unpaired closing statements", stats.unpaired_closing_statements);
      }
    }
    if (requestedLanguage === "python") {
      const tree = artifact.structural_ast;
      addLine(summary, "Native AST nodes", tree.summary.node_count);
      addLine(summary, "Native syntax parsed", tree.summary.syntax_parsed ? "Yes" : "No");
      addLine(summary, "Nodes without independent location", tree.summary.context_only_count);
      addLine(summary, "Python runtime", tree.configuration.python_version);
      addLine(summary, "Execution verified", "No");
    } else {
      addLine(summary, "Grammar verified", "No");
      addLine(summary, "Hardware semantics verified", "No");
    }
    if (flow) {
      addLine(summary, "Control flow regions", flow.regions.length);
      addLine(summary, "Control flow nodes", flow.nodes.length);
      addLine(summary, "Control flow transfers", flow.edges.length);
      const flowDetail = {configuration: flow.configuration, coverage: flow.coverage, limitations: flow.limitations};
      coverageDetail.textContent = JSON.stringify(requestedLanguage === "atlas"
        ? {configuration, coverage, grammar_register:artifact.grammar_register, standard_graph_verification:artifact.standard_graph_verification, standard_semantic_verification:artifact.standard_semantic_verification, standard_ast_verification:artifact.standard_ast_verification, standard_coverage_ledger:artifact.standard_coverage_ledger, standard_boundary_observations:artifact.standard_boundary_observations, standard_outer_grammar:artifact.standard_outer_grammar, standard_control_grammar:artifact.standard_control_grammar, standard_symbol_evidence:artifact.standard_symbol_evidence, standard_operation_evidence:artifact.standard_operation_evidence, standard_transfer_evidence:artifact.standard_transfer_evidence, control_flow:flowDetail}
        : {control_flow:flowDetail}, null, 2);
      coveragePanel.hidden = false;
    }
    overview.replaceChildren(summary);
    const comments = artifact?.standard_comment_records?.records;
    if (comments?.length) {
      const panel = document.createElement("details");
      const heading = document.createElement("summary");
      heading.textContent = `Comments · ${comments.length}`;
      panel.appendChild(heading);
      const owner = snapshot;
      for (const comment of comments) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = `${comment.kind} · line ${comment.span.start.line}`;
        button.addEventListener("click", () => {
          if (snapshot !== owner || sourceStale) return;
          clearSelection();
          void verifySelection(comment.span, ++selectionSerial);
        });
        const text = document.createElement("pre");
        text.textContent = comment.text;
        panel.append(button, text);
      }
      overview.appendChild(panel);
    }
    runStatus.textContent = requestedLanguage === "python"
      ? `Analyzed ${requestedPath}; ${snapshot.items.length} native AST records, ${snapshot.diagnostics.length} diagnostics. ${flow ? "Static/candidate control flow model available; not observed execution." : "No execution or control flow claims."}`
      : `Parsed ${requestedPath}; ${snapshot.items.length} structural candidates, ${snapshot.diagnostics.length} diagnostics. Source bytes verified before/after parsing. No IEEE 716 semantic certification.`;
    diagnostics.replaceChildren();
    if (!snapshot.diagnostics.length) diagnostics.textContent = "No parser diagnostics for this file.";
    for (const [index, message] of snapshot.diagnostics.entries()) {
      const p = document.createElement("p");
      p.textContent = message;
      if (records.diagnostics[index]?.span) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = "Locate diagnostic";
        const owner = snapshot;
        button.addEventListener("click", () => { if (snapshot === owner) void selectRecord("diagnostic", index); });
        p.appendChild(button);
      }
      diagnostics.appendChild(p);
    }
    showNodes();
    void showGraph(snapshot, graphView, current);
  }

  async function analyzeSelected() {
    if (!selectedPath || mode() !== "single") return;
    const requestedPath = selectedPath;
    const requestedLanguage = language();
    const current = ++generation;
    clearAnalysis();
    analyze.disabled = true;
    runStatus.textContent = `Running ${languageLabel()} parser on ${requestedPath}…`;
    try {
      const payload = {path: requestedPath};
      if (requestedLanguage === "atlas") payload.dialect = requestedDialect();
      const data = await jsonRequest(`${apiPrefix()}/analyze`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      if (current !== generation) return;
      displayAnalysis(data, requestedPath, requestedLanguage, current);
    } catch (error) {
      if (current === generation) { clearAnalysis(); runStatus.textContent = error.message; }
    } finally {
      if (current === generation) analyze.disabled = !selectedPath;
    }
  }

  scopeMode?.addEventListener("change", () => {
    selectedPaths.clear();
    selectedPath = null;
    updateScopeControls();
    void loadFiles(0);
  });
  scopeDirectory?.addEventListener("input", invalidateScope);
  scopePreview?.addEventListener("click", previewScope);
  groupAnalyze.addEventListener("click", analyzeGroup);
  scopeClear?.addEventListener("click", () => {
    selectedPaths.clear();
    fileList.querySelectorAll(".atlas-file-entry").forEach(el => el.setAttribute("aria-selected", "false"));
    invalidateScope();
  });
  languageSelect?.addEventListener("change", () => {
    selectedPaths.clear();
    selectedPath = null;
    updateScopeControls();
    if (dialectControls) dialectControls.hidden = language() === "python";
    void loadFiles(0);
  });
  byId("atlas-refresh").addEventListener("click", () => loadFiles(0));
  filter.addEventListener("keydown", event => {if (event.key === "Enter") loadFiles(0);});
  prev.addEventListener("click", () => loadFiles(Math.max(0, offset - pageSize)));
  next.addEventListener("click", () => loadFiles(offset + pageSize));
  analyze.addEventListener("click", analyzeSelected);
  dialectProfile.addEventListener("change", dialectChanged);
  symbolProfile?.addEventListener("change", dialectChanged);
  dialectOptions.addEventListener("input", dialectChanged);
  nodeFilter.addEventListener("input", () => { nodeOffset = 0; showNodes(); });
  byId("atlas-node-prev").addEventListener("click", () => { nodeOffset = Math.max(0,nodeOffset-pageSize); showNodes(); });
  byId("atlas-node-next").addEventListener("click", () => { nodeOffset += pageSize; showNodes(); });
  graphMode.addEventListener("change", () => {
    if (!snapshot) return;
    const view = semanticLens() ? semanticView() : controlLens() ? controlView : sequenceLens() ? sequenceView : treeLens() ? syntaxView : candidateView;
    if (!view || (language() === "python" && !treeLens())) {
      graphMode.value = graphView === controlView && controlView ? "control" : graphView === sequenceView ? "sequence" : graphView === syntaxView ? "syntax" : "candidate";
      return;
    }
    clearSelection();
    graphView = view;
    nodeOffset = 0;
    prepareRecords();
    showNodes();
    void showGraph(snapshot, graphView, generation);
  });
  sourceLocate.addEventListener("click", locateSource);
  sourceText.addEventListener("dblclick", locateSource);
  sourceVerify.addEventListener("click", () => void verifySelection(selection?.span, ++selectionSerial));
  graphRetry.addEventListener("click", () => {
    if (snapshot) void showGraph(snapshot, graphView, generation);
  });
  window.addEventListener("pagehide", () => { ++generation; invalidateScope(); clearExcerpt(); clearGraph(); });
  window.addEventListener("pageshow", event => {
    if (!event.persisted) return;
    analyze.disabled = mode() !== "single" || !selectedPath;
    if (snapshot) {
      void showGraph(snapshot, graphView, generation);
      void verifySelection(selection?.span, ++selectionSerial);
    } else if (!selectedPath) void loadFiles(offset);
    else runStatus.textContent = `Selected: ${selectedPath}. Run structural analysis.`;
  });
  // Active repository changes force document reload via repository_session.js.
  // Page initialization must still explicitly load the source inventory.
  updateScopeControls();
  loadFiles(0);
})();
