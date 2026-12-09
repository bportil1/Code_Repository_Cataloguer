(() => {
  const catalog = window.CODEBASE_CATALOG;
  const svg = document.getElementById("repository-map-svg");
  const viewport = document.getElementById("repository-map-canvas-wrap");
  if (!catalog || !svg || !viewport) return;

  const SVG_NS = "http://www.w3.org/2000/svg";
  const nodes = new Map(Object.entries(catalog.nodes || {}));
  const relationships = catalog.relationships || [];
  const functionTypes = new Set(["function", "method"]);
  const mapQuery = new URLSearchParams(window.location.search);
  const isMapWindow = mapQuery.get("repository_map_window") === "1";
  if (isMapWindow) document.body.classList.add("repository-map-window");
  const initialFocus = mapQuery.get("map_focus");
  const savedLens = mapQuery.get("map_lens");
  const knownLenses = new Set(["structure", "calls", "imports", "similarity", "duplication"]);
  const mapState = {
    selectedId: nodes.has(initialFocus) ? initialFocus : catalog.root_node_id,
    viewMode: mapQuery.get("map_view") === "call-path" ? "call-path" : "symbol",
    lens: knownLenses.has(savedLens) ? savedLens : "structure",
    renderer: isMapWindow && mapQuery.get("map_renderer") === "shared" ? "shared" : "classic",
    persistentHighlight: false,
    requestSerial: 0,
    zoom: 1,
    layout: null,
    currentGraph: null,
    positions: new Map(),
    nodeSizes: new Map(),
    nodeElements: new Map(),
    edgeElements: [],
    drag: null,
    pan: null,
  };
  const neighborCache = new Map();
  const pageIdentity = window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  let sharedModulePromise = null;
  let sharedStylesheet = null;
  let sharedWorkbench = null;
  let activeSharedSnapshot = null;
  const sharedHost = document.getElementById("repository-map-shared");
  const rendererControl = document.getElementById("repository-map-renderer");
  if (rendererControl) rendererControl.value = mapState.renderer;
  // Detaching loads the same standalone Code Analyzer report, with independent
  // controls and the selected node/lens carried through. No graph semantics
  // or source artifacts are serialized into an unsafe HTML popup.
  if (isMapWindow) {
    const depth = mapQuery.get("map_depth");
    if (["1", "2", "3", "5", "10", "all"].includes(depth))
      document.getElementById("repository-map-depth").value = depth;
    for (const [param, id] of [
      ["map_incoming", "repository-map-incoming"],
      ["map_outgoing", "repository-map-outgoing"],
    ]) if (mapQuery.has(param)) document.getElementById(id).checked = mapQuery.get(param) === "1";
    for (const [param, id] of [
      ["map_similarity_depth", "repository-map-similarity-depth"],
      ["map_decay", "repository-map-decay"],
      ["map_import_weight", "repository-map-import-weight"],
      ["map_duplicate_threshold", "repository-map-duplicate-threshold"],
    ]) {
      const value = mapQuery.get(param);
      const control = document.getElementById(id);
      if (value !== null && control && Number.isFinite(Number(value))) control.value = value;
    }
  }

  const outgoing = new Map();
  const incoming = new Map();
  for (const edge of relationships) {
    if (!outgoing.has(edge.source_id)) outgoing.set(edge.source_id, []);
    if (!incoming.has(edge.target_id)) incoming.set(edge.target_id, []);
    outgoing.get(edge.source_id).push(edge);
    incoming.get(edge.target_id).push(edge);
  }

  function el(name, attrs = {}) {
    const item = document.createElementNS(SVG_NS, name);
    Object.entries(attrs).forEach(([key, value]) => item.setAttribute(key, String(value)));
    return item;
  }

  function item(nodeId) {
    return nodes.get(nodeId);
  }

  function isFunction(nodeId) {
    return functionTypes.has(item(nodeId)?.node_type);
  }

  function label(nodeId) {
    const value = item(nodeId);
    if (!value) return nodeId;
    if (functionTypes.has(value.node_type)) return `${value.name}()`;
    return value.name || value.qualified_name || nodeId;
  }

  function qualifiedLabel(nodeId) {
    const value = item(nodeId);
    return value?.qualified_name || value?.path || label(nodeId);
  }

  function ancestors(nodeId) {
    const result = [];
    let current = item(nodeId);
    while (current?.parent_id) {
      current = item(current.parent_id);
      if (!current) break;
      result.push(current);
    }
    return result;
  }

  function ancestorOfType(nodeId, type) {
    return ancestors(nodeId).find(value => value.node_type === type) || null;
  }

  function descendants(nodeId, predicate = () => true, limit = Infinity) {
    const result = [];
    const stack = [...(item(nodeId)?.children || [])].reverse();
    const visited = new Set();
    while (stack.length && result.length < limit) {
      const currentId = stack.pop();
      if (visited.has(currentId)) continue;
      visited.add(currentId);
      const current = item(currentId);
      if (!current) continue;
      if (predicate(current)) result.push(current);
      [...(current.children || [])].reverse().forEach(child => stack.push(child));
    }
    return result;
  }

  function functionsInScope(nodeId, limit = 28) {
    const current = item(nodeId);
    if (!current) return [];
    if (functionTypes.has(current.node_type)) return [current];
    return descendants(nodeId, value => functionTypes.has(value.node_type), limit);
  }

  function modulesInScope(nodeId, limit = 24) {
    const current = item(nodeId);
    if (!current) return [];
    if (current.node_type === "module") return [current];
    return descendants(nodeId, value => value.node_type === "module", limit);
  }

  function containingModule(nodeId) {
    const current = item(nodeId);
    if (current?.node_type === "module") return current;
    if (current?.node_type === "file" && current.metadata?.module_id) {
      return item(current.metadata.module_id) || null;
    }
    return ancestorOfType(nodeId, "module");
  }

  function visibleRelation(edge) {
    return edge.relationship_type === "calls" || edge.relationship_type === "uses_import";
  }

  function uniqueEdges(edges) {
    const seen = new Set();
    return edges.filter(edge => {
      // Distinct recorded call relationships can share endpoints. Preserve
      // every owner record (including evidence) for inspection and exports.
      if (edge.relationship_type === "calls") return true;
      const key = JSON.stringify([edge.source_id, edge.target_id, edge.relationship_type]);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  function graph(nodesList, edges, focusId, layers = null, message = "", metadata = {}) {
    const ids = [...new Set(nodesList.map(value => typeof value === "string" ? value : value.id))]
      .filter(nodeId => nodes.has(nodeId));
    return { ids, edges: uniqueEdges(edges), focusId, layers, message, metadata };
  }

  function mapDepth() {
    const raw = document.getElementById("repository-map-depth")?.value || "1";
    return raw === "all" ? Infinity : Math.max(0, Number(raw) || 1);
  }

  function structureGraph(focusId) {
    const focus = item(focusId);
    if (!focus) return graph([], [], focusId);

    if (focus.node_type === "project" || focus.node_type === "directory") {
      const modules = modulesInScope(focusId, 22);
      const edges = modules.map(module => ({
        source_id: focusId,
        target_id: module.id,
        relationship_type: "contains",
      }));
      return graph(
        [focusId, ...modules],
        edges,
        focusId,
        null,
        modules.length ? "High-level module map. Select a module to reveal its functions." : "No Python modules were found in this scope."
      );
    }

    let context = focus;
    if (focus.node_type === "file") context = containingModule(focusId) || focus;
    if (functionTypes.has(focus.node_type)) context = containingModule(focusId) || focus;

    const functions = functionsInScope(context.id, 26);
    if (functions.length) {
      const ids = [context.id, ...functions];
      const edges = functions.map(fn => ({
        source_id: context.id,
        target_id: fn.id,
        relationship_type: "contains",
      }));
      return graph(ids, edges, focusId, null, "Functions and methods contained by the selected module or class context.");
    }

    const children = (context.children || []).map(childId => item(childId)).filter(Boolean).slice(0, 24);
    return graph(
      [context.id, ...children],
      children.map(child => ({ source_id: context.id, target_id: child.id, relationship_type: "contains" })),
      focusId
    );
  }

  function callScopeGraph(focusId) {
    if (!isFunction(focusId)) {
      // Depth is a hop setting for a focused function, not a size budget
      // for a repository/module/class scope.
      const functions = functionsInScope(focusId, Infinity);
      const ids = new Set(functions.map(value => value.id));
      const edges = relationships.filter(edge =>
        edge.relationship_type === "calls" && ids.has(edge.source_id) && ids.has(edge.target_id)
      );
      return graph([...ids], edges, focusId, null,
        functions.length
          ? "Complete call network for all functions and methods in the selected scope."
          : "No functions are available in this scope.",
        { graphType: "scope_call_network", traversal: { requestedDepth: "all", maximumDepth: null, fullScope: true } }
      );
    }
    return callNeighborhoodGraph(focusId, false);
  }

  function callNeighborhoodGraph(focusId, layered) {
    const depth = mapDepth();
    const includeIncoming = document.getElementById("repository-map-incoming")?.checked !== false;
    const includeOutgoing = document.getElementById("repository-map-outgoing")?.checked !== false;
    const visited = new Set([focusId]);
    const queue = [{ id: focusId, distance: 0, layer: 0 }];
    const layers = new Map([[focusId, 0]]);
    const distances = new Map([[focusId, 0]]);

    for (let cursor = 0; cursor < queue.length; cursor++) {
      const current = queue[cursor];
      if (current.distance >= depth) continue;
      const candidates = [];
      // In Call Path mode keep callers above the focus and callees below it.
      // Once a branch has chosen a direction, continue walking that direction
      // instead of mixing incoming and outgoing hops into the same layer.
      if (includeOutgoing && (!layered || current.layer >= 0)) {
        for (const edge of outgoing.get(current.id) || []) {
          if (edge.relationship_type === "calls" && isFunction(edge.target_id)) {
            candidates.push({ id: edge.target_id, signed: current.layer + 1 });
          }
        }
      }
      if (includeIncoming && (!layered || current.layer <= 0)) {
        for (const edge of incoming.get(current.id) || []) {
          if (edge.relationship_type === "calls" && isFunction(edge.source_id)) {
            candidates.push({ id: edge.source_id, signed: current.layer - 1 });
          }
        }
      }
      for (const candidate of candidates) {
        if (visited.has(candidate.id)) continue;
        visited.add(candidate.id);
        const nextDistance = current.distance + 1;
        distances.set(candidate.id, nextDistance);
        layers.set(candidate.id, layered ? candidate.signed : nextDistance);
        queue.push({ id: candidate.id, distance: nextDistance, layer: candidate.signed });
      }
    }

    const edges = relationships.filter(edge =>
      edge.relationship_type === "calls" && visited.has(edge.source_id) && visited.has(edge.target_id)
    );
    let maximumDepth = 0;
    for (const distance of distances.values()) maximumDepth = Math.max(maximumDepth, distance);
    const fullReachable = depth === Infinity;
    return graph([...visited], edges, focusId, layered ? layers : null,
      layered ? "Static call neighborhood. Arrows show statically resolved call direction." : "Incoming and outgoing statically resolved function calls.",
      {
        graphType: "reachable_call_network",
        traversal: {
          requestedDepth: fullReachable ? "all" : depth,
          maximumDepth,
          fullReachable,
          includeIncoming,
          includeOutgoing,
        },
        distances: Object.fromEntries(distances),
      }
    );
  }

  function importGraph(focusId) {
    if (isFunction(focusId)) {
      const depth = mapDepth();
      const seen = new Set([focusId]);
      const edges = [];
      const first = (outgoing.get(focusId) || []).filter(edge => edge.relationship_type === "uses_import");
      first.forEach(edge => {
        edges.push(edge);
        seen.add(edge.target_id);
      });

      if (depth >= 2) {
        for (const dependencyId of [...seen].filter(id => id !== focusId)) {
          for (const edge of incoming.get(dependencyId) || []) {
            if (edge.relationship_type !== "uses_import" || !isFunction(edge.source_id)) continue;
            edges.push(edge);
            seen.add(edge.source_id);
          }
        }
      }
      return graph([...seen], edges, focusId, null,
        first.length ? "Import-use edges connect functions to dependencies they actually reference." : "No function-level imported dependency usage was resolved for this symbol."
      );
    }

    const scopeFunctions = new Set(functionsInScope(focusId, 26).map(value => value.id));
    const edges = relationships.filter(edge =>
      edge.relationship_type === "uses_import" && scopeFunctions.has(edge.source_id)
    );
    const ids = new Set(scopeFunctions);
    edges.forEach(edge => ids.add(edge.target_id));

    if (!edges.length) {
      const moduleIds = new Set(modulesInScope(focusId, 20).map(value => value.id));
      const moduleEdges = relationships.filter(edge =>
        edge.relationship_type === "imports" && moduleIds.has(edge.source_id)
      );
      moduleEdges.forEach(edge => {
        ids.add(edge.source_id);
        ids.add(edge.target_id);
      });
      return graph([...ids], moduleEdges, focusId, null,
        "Module imports are shown because no function-level usage was resolved in this scope."
      );
    }
    return graph([...ids], edges, focusId, null,
      "Functions are connected to imported dependencies they reference. Shared targets reveal dependency concentration."
    );
  }

  function similarityConfig() {
    return {
      context_depth: Number(document.getElementById("repository-map-similarity-depth")?.value || 1),
      distance_decay: Number(document.getElementById("repository-map-decay")?.value || 0.5),
      external_import_weight: Number(document.getElementById("repository-map-import-weight")?.value || 0.2),
    };
  }

  async function similarityGraph(focusId, duplication = false) {
    if (!isFunction(focusId)) {
      return graph([], [], focusId, null, "Select a function or method to view semantic neighbors.");
    }
    const config = similarityConfig();
    const threshold = duplication
      ? Number(document.getElementById("repository-map-duplicate-threshold")?.value || 0.65)
      : 0;
    const cacheKey = JSON.stringify([focusId, duplication, threshold, config]);
    let payload = neighborCache.get(cacheKey);
    if (!payload) {
      const response = await fetch("/api/similarity/neighbors", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          function_id: focusId,
          limit: duplication ? 12 : 8,
          threshold,
          ...config,
        }),
      });
      payload = await response.json();
      if (!response.ok) throw new Error(payload.error || "Similarity neighbor analysis failed.");
      neighborCache.set(cacheKey, payload);
    }
    const ids = [focusId, ...payload.neighbors.map(value => value.id)];
    const type = duplication ? "duplication" : "similarity";
    const edges = payload.neighbors.map(value => ({
      source_id: focusId,
      target_id: value.id,
      relationship_type: type,
      score: value.score,
    }));
    return graph(ids, edges, focusId, null,
      duplication
        ? `Functions with similarity at or above ${threshold.toFixed(2)} are shown as potential duplicate candidates.`
        : "Nearest semantic neighbors under the current similarity configuration."
    );
  }

  function wrapText(value, max = 22) {
    if (value.length <= max) return [value];
    const words = value.replace(/([._/])/g, "$1 ").split(/\s+/).filter(Boolean);
    const lines = [""];
    for (const word of words) {
      const current = lines[lines.length - 1];
      if (!current || `${current} ${word}`.trim().length <= max) {
        lines[lines.length - 1] = `${current} ${word}`.trim();
      } else if (lines.length < 2) {
        lines.push(word);
      } else {
        lines[1] = `${lines[1].slice(0, Math.max(0, max - 1))}…`;
        break;
      }
    }
    return lines;
  }

  function nodeSize(nodeId) {
    const value = item(nodeId);
    if (value?.node_type === "project") return { width: 220, height: 72 };
    if (value?.node_type === "module") return { width: 210, height: 70 };
    if (value?.node_type === "external") return { width: 170, height: 66 };
    return { width: 190, height: 66 };
  }

  function radialLayout(graphData) {
    const positions = new Map();
    const focusId = graphData.ids.includes(graphData.focusId) ? graphData.focusId : graphData.ids[0];
    if (!focusId) return { positions, width: 1200, height: 800 };

    const others = graphData.ids.filter(id => id !== focusId);
    const rings = [];
    const minimumArcSpacing = 255;
    const firstRadius = 320;
    const ringSpacing = 245;
    let cursor = 0;
    let ringIndex = 0;

    while (cursor < others.length) {
      const radius = firstRadius + ringIndex * ringSpacing;
      const capacity = Math.max(6, Math.floor((2 * Math.PI * radius) / minimumArcSpacing));
      const count = Math.min(capacity, others.length - cursor);
      rings.push({ radius, values: others.slice(cursor, cursor + count), ringIndex });
      cursor += count;
      ringIndex += 1;
    }

    const maxRadius = rings.length ? rings[rings.length - 1].radius : 0;
    const width = Math.max(1200, Math.ceil((maxRadius + 300) * 2));
    const height = Math.max(820, Math.ceil((maxRadius + 260) * 2));
    const center = { x: width / 2, y: height / 2 };
    positions.set(focusId, center);

    rings.forEach(({ radius, values, ringIndex: currentRing }) => {
      const offset = currentRing % 2 ? Math.PI / Math.max(1, values.length) : 0;
      values.forEach((id, index) => {
        const angle = -Math.PI / 2 + offset + (2 * Math.PI * index) / Math.max(1, values.length);
        positions.set(id, {
          x: center.x + Math.cos(angle) * radius,
          y: center.y + Math.sin(angle) * radius,
        });
      });
    });

    return { positions, width, height };
  }

  function layeredLayout(graphData) {
    if (!graphData.layers) return radialLayout(graphData);
    const positions = new Map();
    const groups = new Map();
    graphData.ids.forEach(id => {
      const layer = graphData.layers.get(id) ?? 0;
      if (!groups.has(layer)) groups.set(layer, []);
      groups.get(layer).push(id);
    });

    const keys = [...groups.keys()].sort((a, b) => a - b);
    const horizontalSpacing = 270;
    const verticalSpacing = 185;
    const paddingX = 240;
    const paddingY = 150;
    let maxRow = 1;
    for (const group of groups.values()) maxRow = Math.max(maxRow, group.length);
    const width = Math.max(1200, paddingX * 2 + Math.max(0, maxRow - 1) * horizontalSpacing + 220);
    const height = Math.max(820, paddingY * 2 + Math.max(0, keys.length - 1) * verticalSpacing + 90);

    keys.forEach((layer, rowIndex) => {
      const values = groups.get(layer).sort((a, b) => label(a).localeCompare(label(b)));
      const rowWidth = Math.max(0, values.length - 1) * horizontalSpacing;
      const startX = width / 2 - rowWidth / 2;
      const y = paddingY + rowIndex * verticalSpacing;
      values.forEach((id, index) => {
        positions.set(id, { x: startX + index * horizontalSpacing, y });
      });
    });

    return { positions, width, height };
  }

  function edgeClass(type) {
    if (type === "uses_import" || type === "imports") return "imports";
    if (type === "similarity") return "similarity";
    if (type === "duplication") return "duplication";
    if (type === "contains") return "contains";
    return "calls";
  }

  function svgPoint(event) {
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const matrix = svg.getScreenCTM();
    return matrix ? point.matrixTransform(matrix.inverse()) : { x: 0, y: 0 };
  }

  function clampPosition(nodeId, position) {
    const size = mapState.nodeSizes.get(nodeId) || nodeSize(nodeId);
    const padding = 35;
    return {
      x: Math.max(size.width / 2 + padding, Math.min(mapState.layout.width - size.width / 2 - padding, position.x)),
      y: Math.max(size.height / 2 + padding, Math.min(mapState.layout.height - size.height / 2 - padding, position.y)),
    };
  }

  function clippedEdge(sourceId, targetId) {
    const source = mapState.positions.get(sourceId);
    const target = mapState.positions.get(targetId);
    if (!source || !target) return null;
    const sourceSize = mapState.nodeSizes.get(sourceId) || nodeSize(sourceId);
    const targetSize = mapState.nodeSizes.get(targetId) || nodeSize(targetId);
    const dx = target.x - source.x;
    const dy = target.y - source.y;
    if (!dx && !dy) return { x1: source.x, y1: source.y, x2: target.x, y2: target.y };

    function boundaryFactor(size) {
      const xFactor = dx ? (size.width / 2) / Math.abs(dx) : Infinity;
      const yFactor = dy ? (size.height / 2) / Math.abs(dy) : Infinity;
      return Math.min(xFactor, yFactor);
    }

    const sourceFactor = boundaryFactor(sourceSize);
    const targetFactor = boundaryFactor(targetSize);
    return {
      x1: source.x + dx * sourceFactor,
      y1: source.y + dy * sourceFactor,
      x2: target.x - dx * targetFactor,
      y2: target.y - dy * targetFactor,
    };
  }

  function updateGeometry() {
    for (const [nodeId, group] of mapState.nodeElements.entries()) {
      const position = mapState.positions.get(nodeId);
      const size = mapState.nodeSizes.get(nodeId);
      if (!position || !size) continue;
      group.setAttribute("transform", `translate(${position.x - size.width / 2} ${position.y - size.height / 2})`);
    }

    for (const entry of mapState.edgeElements) {
      const geometry = clippedEdge(entry.edge.source_id, entry.edge.target_id);
      if (!geometry) continue;
      entry.line.setAttribute("x1", geometry.x1);
      entry.line.setAttribute("y1", geometry.y1);
      entry.line.setAttribute("x2", geometry.x2);
      entry.line.setAttribute("y2", geometry.y2);
      if (entry.label) {
        entry.label.setAttribute("x", (geometry.x1 + geometry.x2) / 2);
        entry.label.setAttribute("y", (geometry.y1 + geometry.y2) / 2 - 8);
      }
    }
  }

  function applyCanvasSize() {
    if (!mapState.layout) return;
    const width = Math.max(1, Math.round(mapState.layout.width * mapState.zoom));
    const height = Math.max(1, Math.round(mapState.layout.height * mapState.zoom));
    svg.setAttribute("viewBox", `0 0 ${mapState.layout.width} ${mapState.layout.height}`);
    svg.setAttribute("width", width);
    svg.setAttribute("height", height);
    svg.style.width = `${width}px`;
    svg.style.height = `${height}px`;
    document.getElementById("repository-map-zoom-label").textContent = `${Math.round(mapState.zoom * 100)}%`;
  }

  function setZoom(nextZoom, preserveCenter = true) {
    if (!mapState.layout) return;
    const oldZoom = mapState.zoom;
    const worldCenterX = (viewport.scrollLeft + viewport.clientWidth / 2) / oldZoom;
    const worldCenterY = (viewport.scrollTop + viewport.clientHeight / 2) / oldZoom;
    mapState.zoom = Math.max(0.35, Math.min(1.8, nextZoom));
    applyCanvasSize();
    if (preserveCenter) {
      viewport.scrollLeft = worldCenterX * mapState.zoom - viewport.clientWidth / 2;
      viewport.scrollTop = worldCenterY * mapState.zoom - viewport.clientHeight / 2;
    }
  }

  function centerOnNode(nodeId, behavior = "auto") {
    const position = mapState.positions.get(nodeId);
    if (!position) return;
    viewport.scrollTo({
      left: Math.max(0, position.x * mapState.zoom - viewport.clientWidth / 2),
      top: Math.max(0, position.y * mapState.zoom - viewport.clientHeight / 2),
      behavior,
    });
  }

  function fitMap() {
    if (!mapState.layout) return;
    const xZoom = Math.max(0.01, (viewport.clientWidth - 24) / mapState.layout.width);
    const yZoom = Math.max(0.01, (viewport.clientHeight - 24) / mapState.layout.height);
    setZoom(Math.max(0.35, Math.min(1, xZoom, yZoom)), false);
    viewport.scrollLeft = Math.max(0, (mapState.layout.width * mapState.zoom - viewport.clientWidth) / 2);
    viewport.scrollTop = Math.max(0, (mapState.layout.height * mapState.zoom - viewport.clientHeight) / 2);
  }

  function refreshInlineInspector() {
    const target = document.getElementById("repository-map-inspector-text");
    if (!target) return;
    const selected = item(mapState.selectedId);
    const source = selected?.metadata || {};
    target.textContent = selected ? JSON.stringify({
      node_id: selected.id, type: selected.node_type,
      label: label(selected.id), qualified_name: selected.qualified_name || null,
      source_path: selected.path || source.path || null,
      line_start: source.line_start ?? selected.line_start ?? null,
      line_end: source.line_end ?? selected.line_end ?? null,
    }, null, 2) : "Select a node in the repository map.";
  }

  function clearHighlight() {
    mapState.nodeElements.forEach(group => group.classList.remove("dimmed"));
    mapState.edgeElements.forEach(({ line, label }) => {
      line.classList.remove("dimmed", "highlighted");
      label?.classList.remove("dimmed");
    });
  }

  function highlightNeighborhood(nodeId) {
    const connected = new Set([nodeId]);
    mapState.edgeElements.forEach(({ edge }) => {
      if (edge.source_id === nodeId) connected.add(edge.target_id);
      if (edge.target_id === nodeId) connected.add(edge.source_id);
    });
    mapState.nodeElements.forEach((group, id) => group.classList.toggle("dimmed", !connected.has(id)));
    mapState.edgeElements.forEach(({ edge, line, label }) => {
      const active = edge.source_id === nodeId || edge.target_id === nodeId;
      line.classList.toggle("highlighted", active);
      line.classList.toggle("dimmed", !active);
      label?.classList.toggle("dimmed", !active);
    });
  }

  function restoreSelectionHighlight() {
    if (mapState.persistentHighlight && mapState.currentGraph?.ids.includes(mapState.selectedId))
      highlightNeighborhood(mapState.selectedId);
    else clearHighlight();
  }

  function openNode(nodeId) {
    mapState.selectedId = nodeId;
    if (window.CodebaseCatalogUI?.openNode) {
      window.CodebaseCatalogUI.openNode(nodeId);
    } else {
      renderMap();
    }
  }

  function safeFilename(value) {
    return String(value || "repository")
      .replace(/[^A-Za-z0-9._-]+/g, "-")
      .replace(/^-+|-+$/g, "") || "repository";
  }

  function exportNode(nodeId, graphData) {
    const value = item(nodeId) || {};
    const metadata = value.metadata || {};
    return {
      id: nodeId,
      node_type: value.node_type || "unknown",
      name: value.name || nodeId,
      qualified_name: value.qualified_name || null,
      path: value.path || metadata.path || null,
      parent_id: value.parent_id || null,
      line_start: metadata.line_start ?? null,
      line_end: metadata.line_end ?? null,
      distance_from_focus: graphData.metadata?.distances?.[nodeId] ?? null,
    };
  }

  function canonicalNetworkPayload(graphData) {
    const traversal = graphData.metadata?.traversal || null;
    const publicTraversal = traversal ? {
      requested_depth: traversal.requestedDepth ?? null,
      maximum_depth_reached: traversal.maximumDepth ?? null,
      include_incoming: traversal.includeIncoming ?? null,
      include_outgoing: traversal.includeOutgoing ?? null,
      complete: Boolean(traversal.fullReachable || traversal.fullScope),
      full_scope: Boolean(traversal.fullScope),
    } : null;
    return {
      schema_version: 1,
      graph_type: graphData.metadata?.graphType || `${mapState.lens || "repository"}_map`,
      project: { name: catalog.project_name || "repository" },
      focus_id: graphData.focusId || null,
      view: {
        mode: mapState.viewMode,
        lens: mapState.viewMode === "call-path" ? "calls" : mapState.lens,
      },
      traversal: publicTraversal,
      summary: {
        node_count: graphData.ids.length,
        edge_count: graphData.edges.length,
        maximum_depth_reached: publicTraversal?.maximum_depth_reached ?? null,
        full_reachable: Boolean(traversal?.fullReachable),
        full_scope: Boolean(traversal?.fullScope),
      },
      nodes: graphData.ids.map(nodeId => exportNode(nodeId, graphData)),
      edges: graphData.edges.map(edge => ({
        source_id: edge.source_id,
        target_id: edge.target_id,
        relationship_type: edge.relationship_type,
        score: Number.isFinite(edge.score) ? edge.score : null,
        evidence: edge.evidence || null,
        metadata: edge.metadata || null,
      })),
    };
  }

  function downloadText(filename, content, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  function xmlEscape(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&apos;");
  }

  function graphMl(payload) {
    const lines = [
      '<?xml version="1.0" encoding="UTF-8"?>',
      '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
      '  <key id="node_type" for="node" attr.name="node_type" attr.type="string"/>',
      '  <key id="name" for="node" attr.name="name" attr.type="string"/>',
      '  <key id="qualified_name" for="node" attr.name="qualified_name" attr.type="string"/>',
      '  <key id="path" for="node" attr.name="path" attr.type="string"/>',
      '  <key id="distance" for="node" attr.name="distance_from_focus" attr.type="int"/>',
      '  <key id="relationship_type" for="edge" attr.name="relationship_type" attr.type="string"/>',
      '  <graph id="repository" edgedefault="directed">',
    ];
    payload.nodes.forEach(node => {
      lines.push(`    <node id="${xmlEscape(node.id)}">`);
      lines.push(`      <data key="node_type">${xmlEscape(node.node_type)}</data>`);
      lines.push(`      <data key="name">${xmlEscape(node.name)}</data>`);
      if (node.qualified_name) lines.push(`      <data key="qualified_name">${xmlEscape(node.qualified_name)}</data>`);
      if (node.path) lines.push(`      <data key="path">${xmlEscape(node.path)}</data>`);
      if (Number.isInteger(node.distance_from_focus)) lines.push(`      <data key="distance">${node.distance_from_focus}</data>`);
      lines.push("    </node>");
    });
    payload.edges.forEach((edge, index) => {
      lines.push(`    <edge id="e${index}" source="${xmlEscape(edge.source_id)}" target="${xmlEscape(edge.target_id)}">`);
      lines.push(`      <data key="relationship_type">${xmlEscape(edge.relationship_type)}</data>`);
      lines.push("    </edge>");
    });
    lines.push("  </graph>", "</graphml>");
    return lines.join("\n");
  }

  function dotEscape(value) {
    return String(value ?? "").replaceAll("\\", "\\\\").replaceAll('"', '\\"').replaceAll("\n", "\\n");
  }

  function dotGraph(payload) {
    const lines = ["digraph repository_network {", "  rankdir=LR;"];
    payload.nodes.forEach(node => {
      const labelValue = node.qualified_name || node.name || node.id;
      lines.push(`  "${dotEscape(node.id)}" [label="${dotEscape(labelValue)}", type="${dotEscape(node.node_type)}"];`);
    });
    payload.edges.forEach(edge => {
      lines.push(`  "${dotEscape(edge.source_id)}" -> "${dotEscape(edge.target_id)}" [label="${dotEscape(edge.relationship_type)}"];`);
    });
    lines.push("}");
    return lines.join("\n");
  }

  const svgPresentationProperties = [
    "fill",
    "fill-opacity",
    "stroke",
    "stroke-opacity",
    "stroke-width",
    "stroke-dasharray",
    "stroke-linecap",
    "stroke-linejoin",
    "opacity",
    "font-family",
    "font-size",
    "font-style",
    "font-weight",
    "letter-spacing",
    "paint-order",
    "text-anchor",
    "dominant-baseline",
  ];

  function inlineSvgPresentation(sourceRoot, targetRoot) {
    const sourceElements = [sourceRoot, ...sourceRoot.querySelectorAll("*")];
    const targetElements = [targetRoot, ...targetRoot.querySelectorAll("*")];
    sourceElements.forEach((sourceElement, index) => {
      const targetElement = targetElements[index];
      if (!targetElement) return;
      const computed = window.getComputedStyle(sourceElement);
      svgPresentationProperties.forEach(property => {
        const value = computed.getPropertyValue(property);
        if (value) targetElement.style.setProperty(property, value);
      });
    });
  }

  function serializeVisibleSvg() {
      const clone = svg.cloneNode(true);
      clone.setAttribute("xmlns", SVG_NS);
      clone.setAttribute("width", mapState.layout?.width || svg.getAttribute("width") || 1200);
      clone.setAttribute("height", mapState.layout?.height || svg.getAttribute("height") || 820);
      // Resolve CSS variables/color-mix against the live page before serialization.
      // Standalone SVG viewers do not reliably inherit the Analyzer page's :root
      // custom properties, which otherwise turns nodes/text into SVG defaults.
      inlineSvgPresentation(svg, clone);
      const style = document.createElementNS(SVG_NS, "style");
      const cssText = [];
      for (const sheet of document.styleSheets) {
        try {
          for (const rule of sheet.cssRules || []) cssText.push(rule.cssText);
        } catch (_) { /* local PAH stylesheets are readable; ignore inaccessible sheets */ }
      }
      style.textContent = cssText.join("\n");
      clone.insertBefore(style, clone.firstChild);
      return `<?xml version="1.0" encoding="UTF-8"?>\n${new XMLSerializer().serializeToString(clone)}`;
  }

  function csvValue(value) {
    const raw = value === null || value === undefined ? "" : String(value);
    return `"${raw.replaceAll('"', '""')}"`;
  }

  function downloadBlob(filename, blob) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function exportVisiblePng(filename) {
    const source = new Blob([serializeVisibleSvg()], {type: "image/svg+xml;charset=utf-8"});
    const url = URL.createObjectURL(source);
    const image = new Image();
    try {
      await new Promise((resolve, reject) => {
        image.onload = resolve;
        image.onerror = () => reject(new Error("SVG image could not be rasterized."));
        image.src = url;
      });
      const width = Math.ceil(mapState.layout?.width || 1200);
      const height = Math.ceil(mapState.layout?.height || 820);
      const canvas = document.createElement("canvas");
      canvas.width = width; canvas.height = height;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Canvas 2D export is unavailable in this browser.");
      ctx.fillStyle = "#f7fafd";
      ctx.fillRect(0, 0, width, height);
      ctx.drawImage(image, 0, 0, width, height);
      const png = await new Promise((resolve, reject) =>
        canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error("PNG encoding failed.")), "image/png"));
      downloadBlob(filename, png);
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  function exportCurrentGraph(format) {
    const graphData = mapState.currentGraph;
    if (!graphData?.ids?.length) return;
    if (activeSharedSnapshot && ["svg", "png"].includes(format)) return; // shared toolbar owns graphical exports
    const base = `${safeFilename(catalog.project_name)}-${safeFilename(mapState.viewMode === "call-path" ? "call-path" : mapState.lens)}`;
    if (format === "svg") {
      downloadText(`${base}.svg`, serializeVisibleSvg(), "image/svg+xml;charset=utf-8");
      return;
    }
    if (format === "png") {
      exportVisiblePng(`${base}.png`).catch(error => {
        const status = document.getElementById("repository-map-status");
        status.textContent = `PNG export unavailable: ${error.message}. Try SVG instead.`;
      });
      return;
    }
    const payload = canonicalNetworkPayload(graphData);
    if (format === "csv") {
      const fields = ["source_id", "target_id", "relationship_type", "score"];
      const rows = payload.edges.map(edge => fields.map(field => csvValue(edge[field])).join(","));
      downloadText(`${base}-edges.csv`, [fields.join(","), ...rows].join("\n") + "\n", "text/csv;charset=utf-8");
      return;
    }
    if (format === "graphml") {
      downloadText(`${base}.graphml`, graphMl(payload), "application/graphml+xml;charset=utf-8");
    } else if (format === "dot") {
      downloadText(`${base}.dot`, dotGraph(payload), "text/vnd.graphviz;charset=utf-8");
    } else {
      downloadText(`${base}.json`, `${JSON.stringify(payload, null, 2)}\n`, "application/json;charset=utf-8");
    }
  }

  // Project the actual owner lens, not a new backend traversal. All identity
  // tokens here are page-local render generations, not persistent AST IDs.
  function sharedPresentation(graphData, serial) {
    const lens = mapState.viewMode === "call-path" ? "calls" : mapState.lens;
    const rawEdges = JSON.parse(JSON.stringify(graphData.edges));
    const layout = mapState.viewMode === "call-path" ? layeredLayout(graphData) : radialLayout(graphData);
    const ids = new Set(graphData.ids);
    const palette = {
      module: ["#e9f4fc", "#578bb0"], class: ["#f0edfc", "#8c81bf"],
      function: ["#e9f6f2", "#4e9b87"], method: ["#e9f6f2", "#4e9b87"],
      external: ["#fff7e8", "#ae7c28"],
    };
    const edgeColors = { calls: "#207db4", imports: "#9a6a12", uses_import: "#9a6a12",
      similarity: "#6b5fb5", duplication: "#b42332", contains: "#93abc0" };
    const view = {
      schema: "pah-shared.graph-view@1",
      view_id: `code-analyzer:repository-map:${pageIdentity}:${serial}`,
      source_revision: `page-local-lens-generation:${pageIdentity}:${serial}`,
      graph_role: `code_analyzer.${lens}_map`,
      title: `${mapState.viewMode} / ${lens} — supplied lens records`,
      nodes: graphData.ids.map(id => {
        const kind = item(id)?.node_type || "unknown";
        const [fill, stroke] = Object.hasOwn(palette, kind) ? palette[kind] : ["#ffffff", "#93abc0"];
        return {id, label: label(id), kind,
          group: graphData.layers ? String(graphData.layers.get(id) ?? 0) : kind,
          position: layout.positions.get(id),
          presentation: {fill, stroke, tooltip: qualifiedLabel(id), matched: id === graphData.focusId}};
      }),
      edges: rawEdges.map((edge, index) => {
        if (!ids.has(edge.source_id) || !ids.has(edge.target_id)) throw new Error("Owner lens contains a relationship with an absent endpoint");
        const type = edge.relationship_type;
        // Similarity and duplication are pairwise scores, not directional
        // source dependencies. The owner record and exports are unmodified.
        const directed = !["similarity", "duplication"].includes(type);
        return {id: `relationship-${index}`, source: edge.source_id, target: edge.target_id,
          directed, traceable: type === "calls" || type === "uses_import" || type === "imports" || type === "contains",
          kind: type, label: type, presentation: {stroke: Object.hasOwn(edgeColors, type) ? edgeColors[type] : "#748da8",
            dashed: ["imports", "uses_import", "similarity"].includes(type),
            ...(Number.isFinite(edge.score) ? {annotation: edge.score.toFixed(2)} : {})}};
      }),
      display: {layout: "recorded", coverage: {scope: "exhaustive", total_nodes: graphData.ids.length, total_edges: rawEdges.length}},
    };
    if (graphData.layers) view.display.group_order = [...new Set(view.nodes.map(n => n.group))].sort((a,b) => Number(a)-Number(b));
    return {view, rawEdges, serial, edgeById: new Map(view.edges.map((edge, index) => [edge.id, index])), ids};
  }

  function clearSharedEdgeInspector() {
    const inspector = document.getElementById("repository-map-edge-inspector");
    const text = document.getElementById("repository-map-edge-inspector-text");
    if (text) text.textContent = "";
    if (inspector) { inspector.hidden = true; inspector.open = false; }
  }

  function sharedSelection(event) {
    const snapshot = activeSharedSnapshot;
    if (!snapshot || snapshot.serial !== mapState.requestSerial ||
        event.view_id !== snapshot.view.view_id || event.source_revision !== snapshot.view.source_revision ||
        event.graph_role !== snapshot.view.graph_role) return;
    if (event.kind === "node" && snapshot.ids.has(event.id)) {
      clearSharedEdgeInspector();
      // Exactly the existing Explorer/source navigation and refocus behavior.
      openNode(event.id);
    } else if (event.kind === "edge" && snapshot.edgeById.has(event.id)) {
      const index = snapshot.edgeById.get(event.id);
      const selected = snapshot.rawEdges[index];
      const parallel = snapshot.rawEdges.flatMap((edge, i) =>
        edge.source_id === selected.source_id && edge.target_id === selected.target_id && edge.relationship_type === selected.relationship_type
          ? [{presentation_id: `relationship-${i}`, record: edge}] : []);
      const text = document.getElementById("repository-map-edge-inspector-text");
      const inspector = document.getElementById("repository-map-edge-inspector");
      if (text) text.textContent = JSON.stringify({presentation_id: event.id,
        selected_record: selected, parallel_records: parallel}, null, 2);
      if (inspector) { inspector.hidden = false; inspector.open = true; }
    }
  }

  function setSharedVisible(active) {
    if (sharedHost) sharedHost.hidden = !active;
    viewport.hidden = active;
    const note = document.getElementById("repository-map-shared-note");
    if (note) note.hidden = !active;
    document.querySelectorAll("[data-map-classic-only]").forEach(control => { control.hidden = active; });
    document.querySelectorAll("[data-map-classic-export]").forEach(option => { option.hidden = active; option.disabled = active; });
    const format = document.getElementById("repository-map-export-format");
    if (active && ["svg", "png"].includes(format?.value)) format.value = "json";
  }

  function destroyShared() {
    activeSharedSnapshot = null;
    const previous = sharedWorkbench;
    sharedWorkbench = null;
    previous?.destroy();
    sharedHost?.replaceChildren();
    clearSharedEdgeInspector();
    setSharedVisible(false);
  }

  function loadSharedGraph() {
    if (!sharedModulePromise) {
      // Both URLs are fixed, same-origin offline package assets. No remote fallback.
      const css = new Promise((resolve, reject) => {
        const link = document.createElement("link");
        sharedStylesheet = link;
        link.rel = "stylesheet";
        link.href = "/pah-shared/interactive_graph_view.css";
        link.onload = resolve;
        link.onerror = () => { link.remove(); reject(new Error("Shared graph stylesheet unavailable")); };
        document.head.appendChild(link);
      });
      sharedModulePromise = css.then(() => import("/pah-shared/interactive_graph_view.mjs")).then(api => {
        if (typeof api.mountInteractiveGraphWorkbench !== "function") throw new Error("Installed PAH_Shared lacks the graph workbench");
        return api;
      }).catch(error => { sharedStylesheet?.remove(); sharedStylesheet = null; sharedModulePromise = null; throw error; });
    }
    return sharedModulePromise;
  }

  function showSharedGraph(api, graphData, serial) {
    if (serial !== mapState.requestSerial || mapState.renderer !== "shared") return;
    const snapshot = sharedPresentation(graphData, serial);
    clearSharedEdgeInspector();
    activeSharedSnapshot = null;
    if (sharedWorkbench) {
      // Keep the same shell, including a live detached window, on refocus.
      sharedWorkbench.viewer.update(snapshot.view);
    } else {
      const next = api.mountInteractiveGraphWorkbench(sharedHost, snapshot.view, {
        renderMode: "viewport", allowProgressiveRendering: true,
        edgeAnnotations: true, showEdgeAnnotationControl: true,
        onSelect: sharedSelection,
        onViewportChange: frame => { if (frame.selection?.kind !== "edge") clearSharedEdgeInspector(); },
      });
      sharedWorkbench = next;
    }
    activeSharedSnapshot = snapshot;
    mapState.currentGraph = graphData;
    // Do not retain the hidden Classic graph's DOM or stale drag state.
    svg.replaceChildren();
    mapState.nodeElements.clear(); mapState.edgeElements = []; mapState.drag = null; mapState.pan = null;
    setSharedVisible(true);
    refreshInlineInspector();
    const context = document.getElementById("repository-map-context");
    context.textContent = `${qualifiedLabel(mapState.selectedId)} · ${snapshot.view.title}`;
    const status = document.getElementById("repository-map-status");
    const traversal = graphData.metadata?.traversal;
    status.textContent = `${graphData.message} · ${graphData.ids.length} supplied nodes · ${graphData.edges.length} supplied relationships` +
      (Number.isInteger(traversal?.maximumDepth) ? ` · max hop ${traversal.maximumDepth}` : "") +
      (traversal?.fullReachable ? " · full reachable closure" : traversal?.fullScope ? " · full selected scope" : "");
    // Only highlight a real focus present in the supplied lens; never emit a
    // selection callback during an owner-driven update.
    if (snapshot.ids.has(graphData.focusId)) sharedWorkbench.viewer.select("node", graphData.focusId, {emitSelection:false});
  }

  function renderSvg(graphData) {
    svg.replaceChildren();
    mapState.currentGraph = graphData;
    mapState.nodeElements = new Map();
    mapState.nodeSizes = new Map();
    mapState.edgeElements = [];
    mapState.drag = null;
    clearHighlight();

    const empty = document.getElementById("repository-map-empty");
    const status = document.getElementById("repository-map-status");
    const context = document.getElementById("repository-map-context");
    const selected = item(mapState.selectedId);
    refreshInlineInspector();
    context.textContent = selected
      ? `${qualifiedLabel(selected.id)} · ${mapState.viewMode === "call-path" ? "call path" : mapState.lens}`
      : "Repository map";

    if (!graphData.ids.length) {
      empty.hidden = false;
      empty.textContent = graphData.message || "No nodes are available for this view.";
      status.textContent = graphData.message || "No nodes are available for this view.";
      mapState.layout = { width: 1200, height: 820 };
      mapState.positions = new Map();
      applyCanvasSize();
      return;
    }
    empty.hidden = true;

    const layout = mapState.viewMode === "call-path"
      ? layeredLayout(graphData)
      : radialLayout(graphData);
    const visualFocusId = graphData.ids.includes(graphData.focusId) ? graphData.focusId : graphData.ids[0];
    mapState.layout = layout;
    mapState.positions = layout.positions;
    graphData.ids.forEach(nodeId => mapState.nodeSizes.set(nodeId, nodeSize(nodeId)));
    applyCanvasSize();

    const traversal = graphData.metadata?.traversal;
    const depthStatus = Number.isInteger(traversal?.maximumDepth) ? ` · max hop ${traversal.maximumDepth}` : "";
    const completenessStatus = traversal?.fullReachable
      ? " · full reachable closure"
      : (traversal?.fullScope ? " · full selected scope" : "");
    const traversalStatus = `${depthStatus}${completenessStatus}`;
    status.textContent = graphData.message
      ? `${graphData.message} · ${graphData.ids.length} nodes · ${graphData.edges.length} relationships${traversalStatus}`
      : `${graphData.ids.length} nodes · ${graphData.edges.length} relationships${traversalStatus}`;

    const defs = el("defs");
    ["calls", "imports", "similarity", "duplication"].forEach(type => {
      const marker = el("marker", {
        id: `map-arrow-${type}`,
        viewBox: "0 0 10 10",
        refX: 9,
        refY: 5,
        markerWidth: 6,
        markerHeight: 6,
        orient: "auto-start-reverse",
      });
      marker.appendChild(el("path", { d: "M 0 0 L 10 5 L 0 10 z", class: `map-arrow map-arrow-${type}` }));
      defs.appendChild(marker);
    });
    svg.appendChild(defs);

    const edgeLayer = el("g", { class: "repository-map-edges" });
    for (const edge of graphData.edges) {
      if (!mapState.positions.has(edge.source_id) || !mapState.positions.has(edge.target_id)) continue;
      const type = edgeClass(edge.relationship_type);
      const line = el("line", {
        class: `repository-map-edge repository-map-edge-${type}`,
        "data-source-id": edge.source_id,
        "data-target-id": edge.target_id,
      });
      if (edge.relationship_type !== "contains") line.setAttribute("marker-end", `url(#map-arrow-${type})`);
      edgeLayer.appendChild(line);

      let scoreLabel = null;
      if (Number.isFinite(edge.score)) {
        scoreLabel = el("text", { class: `repository-map-edge-label ${type}` });
        scoreLabel.textContent = edge.score.toFixed(2);
        edgeLayer.appendChild(scoreLabel);
      }
      mapState.edgeElements.push({ edge, line, label: scoreLabel });
    }
    svg.appendChild(edgeLayer);

    const nodeLayer = el("g", { class: "repository-map-nodes" });
    for (const nodeId of graphData.ids) {
      const value = item(nodeId);
      const position = mapState.positions.get(nodeId);
      const size = mapState.nodeSizes.get(nodeId);
      if (!value || !position || !size) continue;
      const group = el("g", {
        class: `repository-map-node repository-map-node-${value.node_type}${nodeId === visualFocusId ? " focus" : ""}`,
        tabindex: 0,
        role: "button",
        "aria-label": `${label(nodeId)}, ${value.node_type}`,
        "data-map-node": nodeId,
      });
      group.appendChild(el("rect", { x: 0, y: 0, width: size.width, height: size.height, rx: 12, ry: 12 }));
      const text = el("text", { x: size.width / 2, y: 25, "text-anchor": "middle" });
      const lines = wrapText(label(nodeId));
      lines.forEach((line, index) => {
        const tspan = el("tspan", { x: size.width / 2, dy: index === 0 ? 0 : 17 });
        tspan.textContent = line;
        text.appendChild(tspan);
      });
      group.appendChild(text);
      const kind = el("text", { x: size.width / 2, y: size.height - 8, "text-anchor": "middle", class: "repository-map-node-kind" });
      kind.textContent = value.node_type;
      group.appendChild(kind);

      group.addEventListener("pointerenter", () => {
        if (!mapState.drag) highlightNeighborhood(nodeId);
      });
      group.addEventListener("pointerleave", () => {
        if (!mapState.drag) restoreSelectionHighlight();
      });
      group.addEventListener("pointerdown", event => {
        if (event.button !== 0) return;
        event.stopPropagation();
        const pointer = svgPoint(event);
        const current = mapState.positions.get(nodeId);
        mapState.drag = {
          nodeId,
          pointerId: event.pointerId,
          offsetX: pointer.x - current.x,
          offsetY: pointer.y - current.y,
          startX: event.clientX,
          startY: event.clientY,
          moved: false,
        };
        group.classList.add("dragging");
        group.setPointerCapture(event.pointerId);
      });
      group.addEventListener("pointermove", event => {
        const drag = mapState.drag;
        if (!drag || drag.nodeId !== nodeId || drag.pointerId !== event.pointerId) return;
        const pointer = svgPoint(event);
        if (Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) > 4) drag.moved = true;
        mapState.positions.set(nodeId, clampPosition(nodeId, {
          x: pointer.x - drag.offsetX,
          y: pointer.y - drag.offsetY,
        }));
        updateGeometry();
      });
      const finishDrag = event => {
        const drag = mapState.drag;
        if (!drag || drag.nodeId !== nodeId || drag.pointerId !== event.pointerId) return;
        const moved = drag.moved;
        mapState.drag = null;
        group.classList.remove("dragging");
        try { group.releasePointerCapture(event.pointerId); } catch (_) { /* already released */ }
        restoreSelectionHighlight();
        if (!moved) openNode(nodeId);
      };
      group.addEventListener("pointerup", finishDrag);
      group.addEventListener("pointercancel", event => {
        if (mapState.drag?.nodeId === nodeId) {
          mapState.drag = null;
          group.classList.remove("dragging");
          clearHighlight();
        }
      });
      group.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          openNode(nodeId);
        }
      });
      mapState.nodeElements.set(nodeId, group);
      nodeLayer.appendChild(group);
    }
    svg.appendChild(nodeLayer);
    updateGeometry();

    requestAnimationFrame(() => {
      centerOnNode(visualFocusId);
      restoreSelectionHighlight();
    });
  }

  function updateControls() {
    const callPath = mapState.viewMode === "call-path";
    document.querySelectorAll("[data-map-view]").forEach(button => {
      button.classList.toggle("active", button.dataset.mapView === mapState.viewMode);
    });
    document.querySelectorAll("[data-map-lens]").forEach(button => {
      button.disabled = callPath && button.dataset.mapLens !== "calls";
      button.classList.toggle("active", (callPath ? "calls" : mapState.lens) === button.dataset.mapLens);
    });
    const effectiveLens = callPath ? "calls" : mapState.lens;
    const similarityControls = document.getElementById("repository-map-similarity-controls");
    similarityControls.hidden = !["similarity", "duplication"].includes(effectiveLens);
    document.getElementById("repository-map-duplicate-threshold-wrap").hidden = effectiveLens !== "duplication";
  }

  async function renderMap() {
    updateControls();
    const serial = ++mapState.requestSerial;
    mapState.currentGraph = null; // prevent exporting a preceding lens while loading
    clearSharedEdgeInspector();
    const status = document.getElementById("repository-map-status");
    const effectiveLens = mapState.viewMode === "call-path" ? "calls" : mapState.lens;
    try {
      let graphData;
      if (mapState.viewMode === "call-path") {
        if (!isFunction(mapState.selectedId)) {
          graphData = graph([], [], mapState.selectedId, null, "Select a function or method to enter Call Path view.");
        } else {
          graphData = callNeighborhoodGraph(mapState.selectedId, true);
        }
      } else if (effectiveLens === "structure") {
        graphData = structureGraph(mapState.selectedId);
      } else if (effectiveLens === "calls") {
        graphData = callScopeGraph(mapState.selectedId);
      } else if (effectiveLens === "imports") {
        graphData = importGraph(mapState.selectedId);
      } else if (effectiveLens === "similarity" || effectiveLens === "duplication") {
        destroyShared(); // do not expose an obsolete frame while fetching new scientific results
        status.textContent = effectiveLens === "similarity" ? "Finding semantic neighbors…" : "Finding duplicate candidates…";
        graphData = await similarityGraph(mapState.selectedId, effectiveLens === "duplication");
      }
      if (serial !== mapState.requestSerial) return;
      graphData = graphData || graph([], [], mapState.selectedId);
      if (mapState.renderer === "shared" && sharedHost && graphData.ids.length) {
        try {
          const api = await loadSharedGraph();
          if (serial !== mapState.requestSerial) return;
          showSharedGraph(api, graphData, serial);
          return;
        } catch (error) {
          if (serial !== mapState.requestSerial) return;
          destroyShared();
          renderSvg(graphData);
          status.textContent += ` · Shared preview unavailable: ${error.message}. Showing Classic.`;
          return;
        }
      }
      destroyShared();
      renderSvg(graphData);
    } catch (error) {
      if (serial !== mapState.requestSerial) return;
      destroyShared();
      renderSvg(graph([], [], mapState.selectedId, null, error.message));
    }
  }

  rendererControl?.addEventListener("change", () => {
    mapState.renderer = rendererControl.value === "shared" ? "shared" : "classic";
    renderMap();
  });

  document.querySelectorAll("[data-map-view]").forEach(button => {
    button.addEventListener("click", () => {
      mapState.viewMode = button.dataset.mapView;
      if (mapState.viewMode === "call-path") mapState.lens = "calls";
      renderMap();
    });
  });
  document.querySelectorAll("[data-map-lens]").forEach(button => {
    button.addEventListener("click", () => {
      if (mapState.viewMode === "call-path") mapState.viewMode = "symbol";
      mapState.lens = button.dataset.mapLens;
      renderMap();
    });
  });

  [
    "repository-map-depth",
    "repository-map-incoming",
    "repository-map-outgoing",
    "repository-map-similarity-depth",
    "repository-map-decay",
    "repository-map-import-weight",
    "repository-map-duplicate-threshold",
  ].forEach(id => {
    const control = document.getElementById(id);
    control?.addEventListener("change", () => renderMap());
  });

  const mapPanel = document.querySelector(".repository-map-panel");
  const fullscreenButton = document.getElementById("repository-map-fullscreen");
  let wasFullscreen = false;
  let preFullscreenCamera = null;
  function refreshFullscreenButton() {
    const active = document.fullscreenElement === mapPanel ||
      mapPanel.classList.contains("repository-map-expanded");
    if (active && !wasFullscreen) {
      preFullscreenCamera = {
        zoom: mapState.zoom,
        left: viewport.scrollLeft,
        top: viewport.scrollTop,
      };
    }
    fullscreenButton.setAttribute("aria-pressed", String(active));
    fullscreenButton.textContent = active ? "Exit fullscreen" : "Fullscreen map";
    document.body.classList.toggle("repository-map-viewport-locked", active);
    if (active && !wasFullscreen) requestAnimationFrame(() => fitMap());
    if (!active && wasFullscreen && preFullscreenCamera) {
      const old = preFullscreenCamera;
      requestAnimationFrame(() => {
        setZoom(old.zoom, false);
        viewport.scrollLeft = old.left;
        viewport.scrollTop = old.top;
      });
      preFullscreenCamera = null;
    }
    wasFullscreen = active;
  }
  fullscreenButton?.addEventListener("click", async () => {
    if (document.fullscreenElement === mapPanel) {
      await document.exitFullscreen();
    } else if (mapPanel.classList.contains("repository-map-expanded")) {
      mapPanel.classList.remove("repository-map-expanded");
    } else if (typeof mapPanel.requestFullscreen === "function") {
      try { await mapPanel.requestFullscreen(); }
      catch (_) { mapPanel.classList.add("repository-map-expanded"); }
    } else {
      mapPanel.classList.add("repository-map-expanded");
    }
    refreshFullscreenButton();
  });
  document.addEventListener("fullscreenchange", refreshFullscreenButton);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && mapPanel.classList.contains("repository-map-expanded")) {
      mapPanel.classList.remove("repository-map-expanded");
      refreshFullscreenButton();
    }
  });

  document.getElementById("repository-map-new-window")?.addEventListener("click", () => {
    const url = new URL(window.location.href);
    url.searchParams.set("repository_map_window", "1");
    url.searchParams.set("map_focus", mapState.selectedId);
    url.searchParams.set("map_view", mapState.viewMode);
    url.searchParams.set("map_lens", mapState.lens);
    url.searchParams.set("map_renderer", mapState.renderer);
    for (const [name, id] of [
      ["map_depth", "repository-map-depth"],
      ["map_similarity_depth", "repository-map-similarity-depth"],
      ["map_decay", "repository-map-decay"],
      ["map_import_weight", "repository-map-import-weight"],
      ["map_duplicate_threshold", "repository-map-duplicate-threshold"],
    ]) url.searchParams.set(name, document.getElementById(id).value);
    url.searchParams.set("map_incoming", document.getElementById("repository-map-incoming").checked ? "1" : "0");
    url.searchParams.set("map_outgoing", document.getElementById("repository-map-outgoing").checked ? "1" : "0");
    // A fresh same-origin report keeps the complete independent map behavior
    // (lenses, source navigation, exports), not a static SVG snapshot.
    const opened = window.open(url.toString(), "_blank");
    if (opened) {
      try { opened.opener = null; } catch (_) { /* hardened browsing contexts */ }
    } else {
      document.getElementById("repository-map-status").textContent =
        "New map window was blocked; allow popups for this local Code Analyzer address.";
    }
  });

  document.getElementById("repository-map-highlight")?.addEventListener("click", event => {
    mapState.persistentHighlight = !mapState.persistentHighlight;
    event.currentTarget.setAttribute("aria-pressed", String(mapState.persistentHighlight));
    restoreSelectionHighlight();
  });

  document.getElementById("repository-map-zoom-in")?.addEventListener("click", () => {
    setZoom(mapState.zoom + 0.10);
  });
  document.getElementById("repository-map-zoom-out")?.addEventListener("click", () => {
    setZoom(mapState.zoom - 0.10);
  });
  document.getElementById("repository-map-center")?.addEventListener("click", () => {
    centerOnNode(mapState.selectedId, "smooth");
  });
  document.getElementById("repository-map-fit")?.addEventListener("click", () => {
    fitMap();
  });
  document.getElementById("repository-map-reset-layout")?.addEventListener("click", () => {
    mapState.zoom = 1;
    renderMap();
  });
  document.getElementById("repository-map-export")?.addEventListener("click", () => {
    const format = document.getElementById("repository-map-export-format")?.value || "json";
    exportCurrentGraph(format);
  });

  viewport.addEventListener("pointerdown", event => {
    if (event.button !== 0 || event.target.closest?.(".repository-map-node")) return;
    mapState.pan = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      scrollLeft: viewport.scrollLeft,
      scrollTop: viewport.scrollTop,
    };
    viewport.classList.add("panning");
    viewport.setPointerCapture(event.pointerId);
    event.preventDefault();
  });
  viewport.addEventListener("pointermove", event => {
    const pan = mapState.pan;
    if (!pan || pan.pointerId !== event.pointerId) return;
    viewport.scrollLeft = pan.scrollLeft - (event.clientX - pan.startX);
    viewport.scrollTop = pan.scrollTop - (event.clientY - pan.startY);
  });
  const finishPan = event => {
    if (!mapState.pan || mapState.pan.pointerId !== event.pointerId) return;
    mapState.pan = null;
    viewport.classList.remove("panning");
    try { viewport.releasePointerCapture(event.pointerId); } catch (_) { /* already released */ }
  };
  viewport.addEventListener("pointerup", finishPan);
  viewport.addEventListener("pointercancel", finishPan);
  viewport.addEventListener("wheel", event => {
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    setZoom(mapState.zoom + (event.deltaY < 0 ? 0.10 : -0.10));
  }, { passive: false });

  window.addEventListener("pagehide", destroyShared);
  window.addEventListener("pageshow", event => { if (event.persisted && mapState.renderer === "shared") renderMap(); });
  window.addEventListener("catalog-node-selected", event => {
    const nodeId = event.detail?.nodeId;
    if (!nodeId || !nodes.has(nodeId)) return;
    mapState.selectedId = nodeId;
    renderMap();
  });

  renderMap();
})();
