# UI-12F-06 — Code Analyzer Repository Map shared workbench preview

## Scope and prerequisites

Baseline: `Code_Repository_Cataloguer-main(5).zip` plus UI-12F-05.
Use the installed PAH_Shared built from UI-12A, UI-12C–E, UI-12F-03A and UI-12F-04A.
The application remains standalone. No vendored assets, host modifications, or external services are required.
The normal default remains Classic, with an explicit Shared workbench (preview) selector.

## Ownership and parity

- The existing frontend graph builders are authoritative for the supplied lens. No new traversal requests or replacement algorithms. In particular the signed Call Path retains its existing caller/focus/callee ordering and the original directional branch rules. The separate backend `call_network_view` API retains its content fingerprint and its own traversal contract.
- All five lenses can be projected with recorded positions, semantic colors and original node IDs. Association score annotations retain zero; similarity and duplicate candidates are presented as undirected non-traceable associations in the preview. Existing owner exports are not reinterpreted. Containment and import links represent recorded owner relationships, not runtime execution.
- Every supplied edge gets a snapshot-local presentation identity. Edge inspector displays the original selected record and all parallel records of the same endpoints/type, even if their SVG lines overlap. Node selection still opens the existing owner source inspector and refocuses the map. Render generation plus page identity binds selection events to the active projection; it is not a persistent repository hash. The owner catalog and owner exports remain authoritative.
- Shared coverage is exhaustive **relative to the supplied lens records**, never a claim that the entire repository was explored. Existing Structure, Imports, Similarity and Duplication lens selection policies are unchanged; arbitrary non-call lens limits remain separate follow-up work. No new source-size caps.
- Shared workbench owns progressive viewport rendering, navigation, trace, annotation controls, fullscreen, live window and graphical exports. Original JSON, edge CSV, GraphML and DOT exports remain in the owner toolbar. Original Classic SVG and PNG exports are available in Classic; shared SVG/PNG are provided by the shared toolbar. The original independent report window remains distinct and carries the requested renderer.
- On synchronous owner refocus the same shared workbench is updated, including its shell if detached. Before asynchronous similarity/duplication requests the obsolete workbench is destroyed (which closes its live popup); the independent report window remains available. Invalid or missing shared assets or projections fall back to Classic with a diagnostic. Stale module completions and selection events cannot reactivate a previous view. Preview is not yet a full replacement: manual node drag, direct-neighbor highlighting, exact visual parity and browser acceptance remain open. Shared tracing is not a replacement for the Call Path traversal.
- Approved local JS/CSS assets are served via the existing `/pah-shared/<asset>` allowlist. Missing approved assets return 503; other names 404. No external fallback.

## Validation

Local commands from the standalone repository, with the updated shared source available:

```bash
PAH_SHARED_GRAPH_MODULE=../PAH_Shared/src/pah_shared/static/interactive_graph_view.mjs PYTHONPATH=.:../PAH_Shared/src python -m pytest -q
PAH_SHARED_GRAPH_MODULE=../PAH_Shared/src/pah_shared/static/interactive_graph_view.mjs node --test tests/test_ui12f05_repository_map_calls.cjs tests/test_ui12f06_repository_map_workbench.cjs
```

Native browser acceptance (not performed in the isolated environment; Flask unavailable):

1. Start the normal standalone application with the repaired installed shared package. Open a repository with callers and callees, parallel recorded relationships, imports and similarity results. Verify Classic remains the initial view.
2. Choose Shared workbench (preview) in Repository Map. Compare every lens's owner node/edge exports before/after. For Call Path compare signed layers, hop depth, incoming/outgoing settings and all-reachable scope; no new network traversal should occur.
3. Select a node and compare source details and refocus; select a relationship and verify exact evidence and all parallel records. Use Overview and change lens to verify stale edge details clear.
4. Test zoom, fit, progressive mode, fullscreen, live detached window, return to page, independent report window and SVG/PNG downloads. Verify owner JSON/CSV/GraphML/DOT still describe the supplied owner lens. Confirm switching to Classic restores drag, neighbor highlighting and original graphical exports.
5. Test a missing shared asset in a disposable local environment and verify visible fallback. Switch away during a slow module import and verify no stale preview activation. Verify hosted operation separately through PAH's existing standalone runtime integration.

## Roadmap / completed-work delta

- UI-12F-06 delivered: opt-in shared workbench for Code Analyzer Repository Map, original graph semantics/exports retained; automated controlled-DOM and Python checks. Not live acceptance, not retirement of Classic.
- UI-12F-07 next: HSQA_DBN integration feasibility against its current Dash/Plotly implementation; avoid replacing scientific plots indiscriminately.
- UI-12F-08 pending: cross-consumer native acceptance and remaining parity gaps. Non-call lens selection policy audit, parallel edge geometry and persistent source-provenance mapping remain open where applicable.
- UI-13–17 and P1/P2 remain pending. LT-01 full module/submodule synchronization remains deferred; no broad migration implied by this preview.

Canonical Universal Roadmap, completed-work ledger and pending TODO documents are not overwritten by this patch.
