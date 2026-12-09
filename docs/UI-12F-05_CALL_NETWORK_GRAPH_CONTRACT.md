# UI-12F-05 — Code Analyzer call-network graph contract migration

## Ownership and contract

Baseline: supplied `Code_Repository_Cataloguer-main(5).zip`. This standalone source patch changes the unused P5-17 Python display adapter from `pah-shared.graph@1` to `pah-shared.graph-view@1`. Its import name `shared_call_network_graph` is retained, but callers of that pilot must adopt the new versioned output; the old shape is not silently returned. The existing public `CodeAnalyzer.call_network()` and `/api/repository/network` owner contracts are unchanged. No PAH Host, ATLAS provider, AST resolution or similarity algorithm changes are made.

`CodeAnalyzer.call_network_view(focus_id, depth=None, include_incoming=True, include_outgoing=True)` builds a single source network, then returns a `code-analyzer.call-network-presentation@1` envelope. Standalone Flask exposes the same operation at `POST /api/repository/network/view` (JSON focus_id; depth a nonnegative integer, null or `all`; explicit boolean direction flags). The current classic Repository Map does not call this new route yet.

| Field | Meaning |
| --- | --- |
| `network` | Detached copy of the original reachable_call_network@1 artifact including paths, line spans, original evidence, metadata and traversal summary. |
| `graph_view` | Validated-shape presentation for the PAH_Shared graph-view@1 renderer; original node IDs, explicit directed calls, optional recorded positions or circular layout. |
| `coverage_basis` | `supplied_network_snapshot`: all supplied records, not necessarily all functions or calls in the repository. |
| `edge_index_by_id` | Mapping from each presentation edge ID to the exact index of its original owner edge within this snapshot. |

Parallel relationships are not collapsed. `call-N` is a snapshot-local display identity, not a persistent AST edge or call-site identifier. The view's SHA-256 source revision hashes canonical JSON of the complete owner network including ordered records, evidence and traversal. It is a content fingerprint, not a workspace/session identity, filesystem revision guarantee or authorization token. Consumers must bind selection callbacks to the current workspace/repository instance and matching `view_id`, `source_revision` and `graph_role` before looking up original nodes or edge indices. Do not rebind old display IDs to a refreshed owner artifact. An identical owner artifact has an identical content fingerprint even across instances.

`exhaustive` coverage in the presentation means every supplied network node and edge is projected. It does not mean traversal reached all functions, and it never implies coverage of runtime or unresolved calls. The title retains whether the owner traversal was complete, incomplete or unknown; the owner artifact remains authoritative for traversal depth, direction and repository counts. Traceable edges describe only recorded static relationships. The shared presentation export is not a substitute for the owner evidence JSON. No invented source positions or inferred call-site records are added.

## Classic call-map repairs

- Preserve each supplied recorded call relationship through the browser graph builder and JSON export, even when its endpoints and kind match another edge. This cannot recover records that were already merged or not resolved by the AST producer. Parallel lines may overlap in Classic.
- When the Calls lens selects a repository, module or class, include all recorded functions within that selected scope regardless of the hop setting. Hop depth still controls focused function neighborhoods. Other lenses retain existing scope/neighborhood selection behavior pending individual review; this is not a claim that all limits in all graph workflows have been eliminated.
- Use a cursor-based traversal queue and iterative maxima instead of large spread-argument calls. No change to existing directional Call Path branch policy or renderer.

## Local acceptance

```bash
PAH_SHARED_GRAPH_MODULE=../PAH_Shared/src/pah_shared/static/interactive_graph_view.mjs python -m pytest -q tests/test_p5_17_shared_call_graph_pilot.py tests/test_ui12f05_call_network_view.py tests/test_repository_network.py tests/test_repository_map_frontend.py tests/test_repository_map_explorer_parity.py tests/test_repository_map_data.py tests/test_pah_shared_version_contract.py
node --test tests/test_ui12f05_repository_map_calls.cjs
```

The Python tests exercise the actual shared JS validator and layout (requires Node and the local updated PAH_Shared source), not a second implementation. The frontend tests execute the real graph builder and owner JSON export logic with a synthetic catalog, without mounting SVG. Browser/HTTP acceptance requires the local installed application dependencies. No external services are needed.

## Roadmap / completed-work delta

- UI-12F-05: contract migration and call-map evidence repairs delivered; HTTP and live acceptance outstanding.
- UI-12F-06: pending. Integrate the canonical graph workbench into the actual Code Analyzer UI, preserving owner inspectors, evidence, independent-window context, all original export formats, and the signed directional Call Path semantics. The existing frontend and backend traversals are not interchangeable: Call Path follows signed branches while the backend can mix enabled directions. Keep the actual selected graph authoritative, and explicitly resolve this parity issue before switching the default. Review remaining non-call lens caps and show explicit coverage, not silent truncation. No graph-only detachment that loses required evidence controls.
- UI-12F-07/08: HSQA_DBN feasibility and cross-consumer acceptance remain pending.
- LT-01: full ecosystem module/submodule synchronization of shareable underlying objects remains deferred long-term; no expansion of this patch into domain-independent migration.

Canonical Universal Roadmap and ledger are not modified by this standalone patch.
