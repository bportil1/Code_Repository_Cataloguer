# Code Analyzer

## User Manual

*A practical guide to repository exploration, relationship analysis, similarity research and ATLAS structural inspection*

**PREPARED & AUTHORED BY**
**BRYAN PORTILLO**
Code Analyzer software integration and documentation

| Edition | Audience | Distribution |
| --- | --- | --- |
| 4 December 2026 · Source-aligned | Software researchers, developers, evaluators | External user documentation |

## Attribution and scope

Code Analyzer's Python catalog, local interface, similarity tools and module integration are documented here as part of the Code Repository Cataloguer research-software project. The bundled ATLAS engine is a copied snapshot of work from the **prior standalone ATLAS analysis project**. ATLAS results are structural and **unverified**. The separate provenance of that engine must not be conflated with the Code Analyzer integration work. The statements in this manual describe capabilities observable in the supplied version, not a claim of exclusive authorship of all dependencies or underlying techniques.

> **START HERE** — Choose a local repository → inspect **Repository Map** → open a symbol → use **Dependencies** or **Definitions** for source relationships → use **Similarity** for Python function comparisons → use **ATLAS** only when the repository contains supported ATLAS sources.

## 1. Requirements and first session

Code Analyzer is a local application. Python **3.10+** is required; NumPy provides the core numerical dependency. The browser additionally needs Flask and a compatible locally installed `pah-shared` table component. See [INSTALL.md](INSTALL.md) for environment setup, optional packages and PAH integration.

Start the standalone UI from its repository checkout:

```bash
python run.py /absolute/path/to/repository
```

Open `http://127.0.0.1:5000`. The executable also accepts `--port`, `--exclude` and `--no-gitignore` options. An installed `CodeAnalyzer` Python API and `code-catalog-report` HTML reporter work without starting Flask.

### Interface at a glance

| Main view | Purpose | Source scope |
| --- | --- | --- |
| **Repository Map** | Browse a tree, choose a symbol and explore structural or relationship lenses | Python AST catalog |
| **Dependencies** | Inspect module-level imports, dependency uses and redundancy context | Python AST catalog |
| **Definitions** | Find recorded modules, classes, functions and methods | Python AST catalog |
| **Similarity** | Compare functions, build matrices, find duplicate candidates and clusters | Python functions / methods |
| **ATLAS** | Inspect ATLAS file inventory, structural candidates, source locations and diagnostics | `.as`, `.atl`, `.atlas` |

The five views share a repository selection, but **they do not share a single language-semantic model**. The Python workflows are not applied to ATLAS files simply because both appear in the same interface.

## 2. Open, switch and refresh repositories

1. Start Code Analyzer with the intended directory, or enter another local absolute path in **Repository path**.
2. Select **Open repository**. The application rebuilds repository-scoped Python catalog state for the newly selected root.
3. Check the repository name, root path and summary. The catalog search box helps find paths or symbols.
4. After editing files outside the application, select **Reanalyze** to reload the source catalog.
5. If an operation reports stale source, verify the intended repository and refresh rather than reusing an old result.

Open/reload is a process-local operation. A separate Code Analyzer process can remain bound to a different repository when launched independently, including through PAH's optional instance manager.

> **SOURCE-REVISION NOTE** — An on-screen line, call edge, or similarity measurement represents the source state inspected by that operation. Refresh after external edits. Source fingerprints and staleness checks improve consistency but do not constitute a permanent snapshot of an actively changing repository.

## 3. Repository Map

The default view uses three functional areas:

| Area | What to do |
| --- | --- |
| **Repository** (left) | Expand the hierarchy; select a file or symbol |
| **Repository Map** (center) | Change relationship lens, traversal depth and visualization controls |
| **Symbol Inspector** (right) | Read source-linked metadata and relations for the selected symbol |

### 3.1 Choose a relationship lens

- **Structure** — containment and symbol organization.
- **Calls** — statically resolved incoming and outgoing calls.
- **Imports** — module imports and symbol-level import use where available.
- **Similarity** — relationship edges drawn from the Python similarity configuration.
- **Duplication** — candidate duplicate relationships under the selected threshold.

Use **Symbol Map** for local neighborhood exploration or **Call Path** to follow a call network from a selected Python function or method.

### 3.2 Set traversal and inspection controls

Choose a map depth (1, 2, 3, 5, 10 hops, or **All reachable**) and decide whether incoming and/or outgoing edges are included. **All reachable** is a graph traversal of *statically resolved* relationships; it is not a runtime call trace, and it does not discover dynamically constructed edges that the analyzer never resolved.

When the Calls lens is focused on a repository, module or class rather than a function, it includes all recorded functions and methods in that selected scope. Hop depth applies to focused function traversal; it does not cap the number of functions in a scope. Distinct recorded call relationships remain separate in the JSON export, even when their endpoints match.

You can drag nodes, pan the background, use Ctrl+scroll zoom, center the selection, fit the map, reset the layout, highlight neighbors, open a fullscreen map or request a new map window. These controls change the presentation, not the underlying source repository.

### 3.3 Export a map

The Repository Map exposes export options for:

| Format | Intended use |
| --- | --- |
| **JSON** | Reuse node/edge attributes and traversal metadata |
| **GraphML** | Import graph topology into compatible tools |
| **Graphviz DOT** | Render or analyze graph relationships externally |
| **SVG / PNG** | Save the visible map view for presentation |
| **CSV** | Export the visible edge relationships |

Exported graph scope follows the view and selection indicated by the interface. A visible-map image is not a substitute for an exhaustive source-dependency database.

## 4. Dependencies and Definitions

Use **Dependencies** to inspect module import relationships and to distinguish two different cases: repeated or likely redundant imports *within* a module, versus shared dependency hotspots *between* modules. When offered, switch between list and directory-hierarchy displays and choose internal/external filtering.

Use **Definitions** to locate Python modules, classes, functions and methods. Confirm the selected symbol and its source location before acting on results. Search and filtering operate on the current indexed repository state.

The catalog also records `uses_import` relationships when a function or method actually references an imported binding. This is distinct from a module-level `imports` relationship, and the distinction matters when asking which functions depend on a package.

## 5. Similarity analysis

The **Similarity** view offers four modes: **Pairwise Similarity**, **Similarity Matrix**, **Duplicate Candidates**, and **K-means Clusters**. They share the analysis controls visible in the interface.

### 5.1 Pairwise similarity

1. Select two Python functions/methods from the current catalog.
2. Set **context depth**, **distance decay** and **external import weight**.
3. Run the comparison.
4. Review the total score, source comparison and per-depth or matched-factor explanation where provided.

Pairwise comparison uses descriptor vectors plus rooted incoming/outgoing call neighborhoods. Context depth controls how many relationship layers contribute; decay reduces contributions at greater distance. The internal-edge weight is fixed by the implementation, while external-import influence can be adjusted. It is an engineered similarity measure—not proof of semantic equivalence or duplicate behavior.

### 5.2 Similarity matrix

Generate a repository-wide matrix for supported Python functions. The matrix browser can request exact **windows**, keeping the interactive display manageable without presenting the window as the whole matrix.

The **Download CSV** path streams the **complete** matrix using the currently selected similarity settings. PAH_Shared supplies the table presentation and additional table exports when installed; Code Analyzer remains responsible for computing the similarities.

> **WINDOW VS COMPLETE DATA** — A 25×25 browser window is an incomplete view, not an approximation of the displayed cells. Do not interpret an incomplete window as a complete matrix export.

### 5.3 Duplicate candidates and duplication health

1. Choose a similarity threshold and analysis settings.
2. Run **Duplicate Candidates**.
3. Inspect ranked pairs and their shared factors/source context.
4. Review repository-level duplication burden, function coverage, duplicate pair rate and mean nearest-neighbor similarity.
5. Optionally preserve a **browser-local baseline** to compare a later state.

A high similarity score is a *review candidate*. It does not establish redundant functionality or justify an automatic deletion.

### 5.4 K-means clusters

Choose the number of clusters (`k`) and run clustering. The implementation treats each function's matrix row as a similarity profile, computes deterministic K-means with a configured seed, and displays a two-dimensional PCA projection. Inspect membership and common factors; the plot's spatial distances are a visualization of similarity profiles, not physical or causal distances.

## 6. ATLAS — structural source inspection

ATLAS is a separate, **read-only** route derived from the prior standalone ATLAS analysis project's parser snapshot. It accepts files with these suffixes:

```text
.as   .atl   .atlas
```

### 6.1 Inspect an ATLAS file

1. Open a local repository containing one or more supported files.
2. Switch to **ATLAS**.
3. Use the inventory filter, file list, and pagination to choose a file.
4. Select the file and start its analysis.
5. Review structural candidate nodes, operation or statement labels, source spans and diagnostics.
6. Select a node to inspect its source-linked properties. Reanalyze if the source has changed.

The standalone browser uses `/api/atlas/files` and `/api/atlas/analyze` for these actions. Input files stay within the selected local repository. Path containment, source fingerprinting and checks around symlinks are applied by the provider navigation layer.

### 6.2 Dialect selection

The live dialect selector is generated from the local registered standard profiles.
`GET /api/atlas/standard-profiles` lists selectable partial targets and
separate research targets. Select `ieee-716-1995` for the 1995 profile or
`ieee-716-1989` for the 1989 profile. Planned editions and unknown vendor
dialects are rejected by the analysis API. Generic presets remain separate
from standard profiles.

The default generic dollar convention and the semicolon, mixed and custom
conventions remain available for exploratory structural inspection. Select
**IEEE 716-1989 — partial standard profile** to explicitly target IEEE Std
716-1989, *C/ATLAS Test Language*. This initial profile fixes the statement
terminator to `$` (§3.2.6), records a section-level requirements inventory,
and exposes source-linked program/module boundary head candidates (§4.1).
Generic BEGIN/END pairing is disabled for this profile. Use the Coverage panel
for its reference, limitations and boundary observations.

The partial standard lexer (introduced before profile revision 4) recognizes fixed-position flag
and number fields (including abbreviated step numbers and blank fields),
column-one B/C commentary ending at `$`, E flags, apostrophe-delimited fields,
C-prefixed character literals, B/O/X digital numbers and decimal magnitudes
(§15.1–15.4 and §18.5.4.1–3). Commentary is preserved as trivia rather than
executable statements. Malformed headers, invalid digital digits, unsupported
source characters and incomplete quoted/comment fields produce diagnostics.
A column-one B or C at a statement boundary is a commentary flag; unnumbered
executable statements need their blank fixed fields. Generic dialects are
not affected.

Profile revision 3 adds `standard_outer_grammar` to analysis and validation JSON and the browser Coverage panel. It checks program/module delimiter shape, required module names, matching closing names, nesting, duplicate module names and incomplete pairs (§4.1, §18.3.3, §18.4.4.1). Body statements retain their source-linked IDs but are not grammar-validated. Standalone modules and fragments are not required to contain a complete program. Generic graph views remain structural; the new artifact is not a control-flow graph.

Profile revision 4 adds `standard_control_grammar` to analysis and validation JSON and the Coverage panel. It pairs source-linked `DEFINE, 'label', PROCEDURE` / `END, 'label'` envelopes (including GLOBAL and EXTERNAL forms), `IF, …, THEN` / `ELSE` / `END, IF`, `WHILE, …, THEN` / `END, WHILE`, and `FOR, …, THEN` / `END, FOR` (§6.7, §10.1–10.3, §18.3.3, §18.4.4.5). Flat block records identify their containing unit, parent block, branch and boundary statement IDs. Diagnostics cover mismatched endings, duplicate/misplaced ELSE, empty control segments, missing endings, mismatched procedure labels and nonempty external procedure bodies. LEAVE records identify enclosing structure candidates; explicit STEP targets remain unresolved. Only envelope shape is checked; nonempty body statements are not necessarily valid procedural statements. Parameter contents, expression syntax, contextual label/message restrictions, procedure placement within the preamble, step resolution and timing/digital structures remain incomplete. The standard profile still does not emit a verified control-flow graph or claim conformance. Generic dialects are unchanged.

This is not a complete lexer or standards-conforming grammar. Contextual
label/string character rules, special escapes, operator/keyword matching,
statement-number inheritance, separate entry flags, complete formal
productions, declarations, control flow and semantic validation remain to be
implemented or verified. Signs and ambiguous hyphens remain separate tokens.
Only the `strict` advanced setting is accepted; keep the symbol selector at
explicit rules only. Select a generic convention for custom rules. An unknown
profile or conflicting override is rejected rather than silently substituted.
Both individual and group analysis accept the same profile ID
`ieee-716-1989`. Generic analysis remains unchanged.

### 6.3 What the ATLAS output means

| Capability | Current provider status |
| --- | --- |
| Lexical and structural recognition | Advertised |
| Symbols and references | Advertised as structural evidence |
| Diagnostics and source spans | Advertised |
| Verified semantics | **Not advertised** |
| Function similarity | **Not advertised** |
| Verified grammar/IEEE 716 compliance | **Not established** |
| Executing or simulating hardware behavior | **Not provided by this viewer** |

An accepted file can yield structural candidate nodes with explicitly unverified confidence. A diagnostic records the parser's observation; it is not proof of a specific real-world hardware behavior. Source digests verify that bytes matched around local parsing, not that a multi-user repository was immutably frozen.

This ATLAS path does not automatically integrate into the Python similarity matrix, Python refactoring operations or Python AST source index. For further provenance of the parser snapshot, see its bundled upstream-origin record, which will be reconciled during release cleanup.

### 6.4 IEEE 716-1995 partial profile

Choose the 1995 profile in the ATLAS view and analyze a local source file.
Use **Detailed AST hierarchy** to expand typed syntax and select a node to
navigate to its source. The source sequence and program overview provide
other views of the same revision. Comment records preserve the complete
comment span through the terminator. Available relationship lenses contain
partial, source-linked evidence. Reanalyze after editing a source file.

For a directory, select a source scope and use the group analysis controls.
The 1995 profile does not resolve cross-file bindings. File containment and
source-local relationships do not establish cross-file linkage.

The AST, semantic-evidence and graph verification reports check internal
consistency. Type compatibility, runtime behavior and complete grammar
conformance remain unverified. See [ATLAS95_COVERAGE.md](ATLAS95_COVERAGE.md)
for inventory counts and fixture observations. Exact-name observations
are not verified productions.

From the repository root, run the local checks with

```bash
PYTHONPATH=. python scripts/atlas95_standalone_acceptance.py
PYTHONPATH=. python scripts/atlas95_pah_acceptance.py
PYTHONPATH=. python scripts/atlas95_verify_large.py --statements 3000
PYTHONPATH=. python scripts/atlas95_coverage_report.py --json
```

The standalone command accepts `--web` for Flask test-client checks.
The host-contract command accepts `--require-web` to fail when Flask is
missing. Neither command verifies a live PAH host or interactive browser.
The coverage report can be regenerated without external services.

## 7. Optional source-changing function moves

The standalone application retains a specialized **top-level Python function move** workflow. Unlike the analysis views, applying a move **changes source files**.

1. Choose an eligible top-level Python function and an appropriate destination Python module.
2. Request **Preview**. Inspect the diff and warnings, including any direct imports that may require manual updating.
3. Apply only if the change is intended and your source is safely version controlled.
4. Reanalyze to inspect the resulting repository.
5. Use **Undo last move** only if the application confirms the expected post-change file revisions remain intact.

The change service rejects unsupported symbols (including nested functions and methods), same-file moves, duplicate target names and stale plans. It checks parseable Python source, original file revisions and transaction state; backups and recovery records are stored beneath `.codebase_catalog/`. Its descriptor-safe source operations require compatible POSIX filesystem capabilities.

> **SOURCE-CHANGE CAUTION** — This feature is not an automatic import-refactoring engine or general-purpose editor. Review and test affected imports and callers after a move. If another editor has changed the files, the application may refuse the move or undo rather than overwriting it.

## 8. Python API and CLI

Consumers can use the reusable `CodeAnalyzer` façade without Flask:

```python
from code_analyzer import CodeAnalyzer

analyzer = CodeAnalyzer('/absolute/path/to/python/repository')
print(analyzer.status())
catalog = analyzer.catalog()
network = analyzer.call_network('function:module.example', depth=None)
```

**The `focus_id` above is illustrative**; obtain actual node IDs from the current catalog before invoking call-network or similarity operations.

Common API operations:

| Operation | Purpose |
| --- | --- |
| `catalog()` / `catalog_dict()` | AST catalog and serializable representation |
| `lookup_source_files()` / `lookup_symbols()` | Search the rebuildable local source index |
| `lookup_dependencies()` | Query indexed call and import relationships |
| `call_network(focus_id, depth=...)` | Return bounded or all-reachable static call network |
| `call_network_view(focus_id, depth=...)` | Return the original network and its PAH_Shared graph-view@1 presentation, with revision-bound edge indices |
| `compare(left_id, right_id, ...)` | Compare two supported function identities |
| `similarity_matrix()` | Compute a complete similarity matrix |
| `similarity_matrix_window(...)` | Compute an explicitly partial rectangular view |
| `iter_similarity_matrix_csv(...)` | Stream the complete matrix as CSV |
| `duplicate_candidates(...)` / `clusters(k=...)` | Candidate matching and grouped similarity profiles |
| `preview_function_move(...)` | Preview a supported source-changing operation |

For a navigable HTML report, run:

```bash
code-catalog-report /absolute/path/to/python/repository -o catalog_report.html
```

Run `code-catalog-report --help` to see its current arguments. The legacy `python codebase_catalog.py` command remains available in the checkout.

## 9. Output provenance and local data

| Artifact or state | Where it lives | Interpretation |
| --- | --- | --- |
| Rebuildable source index | Analyzed repository's `.codebase_catalog/` | A cache of local source/symbol/dependency facts |
| Similarity pair cache | `.codebase_catalog/similarity_pairs.sqlite3` | Reusable exact measurements under compatible inputs and settings |
| Source-move backups and transactions | `.codebase_catalog/` | Local recovery/undo support, not a substitute for version control |
| HTML catalog report | Explicitly selected output path | Standalone navigable report |
| Graph and matrix exports | Browser download path | Derived from the selected view or API scope |

Analysis does not require sending source code to an external scanning service. Any externally managed repository synchronization, optional package installation or separate tooling is outside the analyzer's core local computation.

## 10. Standalone versus PAH-hosted operation

**Standalone Code Analyzer** owns the repository selection, AST/ATLAS analysis, caches, user interface, and specialized source-change operations. **PAH** may provide workspace context, open additional supervised processes, route instances, and display module-level status when the installed integration supports it.

PAH does not convert ATLAS structural observations into verified semantics, does not own the similarity algorithms, and does not make concurrent edits of the same repository automatically safe. Consult [INSTALL.md](INSTALL.md) for the module entry point, environment requirements and independent-launch workflow.

## 11. Troubleshooting and good practice

| Symptom | Action |
| --- | --- |
| Browser does not start | Check Python environment, Flask installation, `pah-shared` version, and local port |
| Empty Python catalog | Verify root path, supported `.py` files, Git ignore rules and source indexing |
| Old symbols or stale comparison | Reanalyze the selected repository |
| Similarity calculation is costly | Start with pairwise analysis or matrix windows; export complete CSV when needed |
| ATLAS list is empty | Confirm supported suffixes and select the intended repository |
| ATLAS parse reports candidates and warnings | Treat them as unverified structure; inspect diagnostics and source spans |
| A move cannot apply or undo | Inspect revision checks, platform restrictions and pending transaction records; do not force an overwrite |
| PAH cannot launch a new instance | Verify the `pah.runtimes` integration and web dependencies in the host environment |

For defensible results: retain input revisions, record similarity configuration, distinguish partial matrix windows from complete exports, and avoid treating structural candidates or clusters as evidence of runtime equivalence.

## 12. Glossary

| Term | Meaning |
| --- | --- |
| AST | Abstract syntax tree obtained from Python source parsing |
| Call neighborhood | Statically resolved incoming/outgoing relations around a function or method |
| Similarity profile | One function's comparisons with other functions in the selected repository |
| Duplicate candidate | A function pair above a selected similarity threshold; subject to review |
| ATLAS structural candidate | Source-linked item produced by the integrated ATLAS parser, not semantically verified |
| PAH instance | An independently supervised process representing one module invocation |
| Source index | Rebuildable repository-local reference data used for lookup and refresh |

---

**Document authored by Bryan Portillo.** This guide describes the Code Analyzer application, its Code Repository Cataloguer distribution, and its integration with a prior standalone ATLAS engine-derived ATLAS parser. The latter remains an acknowledged antecedent. Other software and scientific methods retain their respective origins.

### Structured analytical export (GS-22)

After analyzing a reviewed source group, select **Download structured analysis ZIP**
under **Structured analytical export**. Export is local and requires a persisted,
consistent snapshot. Historical or partial exports require the explicit checkbox;
source freshness is checked sequentially, not atomically. The archive contains
private source text, literal values and evidence, so do not publish it by accident.

The `code-analyzer.structured-export@1` package is independent of ML_Lab:

| Entry | Content |
| --- | --- |
| `manifest.json` | Revision, snapshot and repository identity; coverage; index verification; SHA-256 of each other entry's uncompressed bytes; entry sizes and table row counts |
| `snapshot.json` | Complete original sealed group analysis, including source text, provider-native ASTs, source spans, configuration, control flow, graph views and evidence |
| `source_manifest.json`, `sources.jsonl` | Reviewed scope and one source identity/status record per member |
| `graph_nodes.jsonl`, `graph_edges.jsonl` | One record per node/edge per lens, including original graph record and evidence mapping; join on `(lens,id)` |
| `relationships.jsonl`, `relationship_targets.jsonl`, `relationship_facets.jsonl` | Normalized semantic evidence and all target/facet occurrences; join by relationship identity |
| `diagnostics.jsonl` | Retained provider diagnostics with source identity, fingerprint and ordinal |
| `metrics.json`, `graph_metrics.csv` | Audited aggregate counts by lens and other classifications |
| `file_metrics.csv` | One row per reviewed file, with file-local graph counts and relationship/diagnostic counts; join on `source_id` |

All text is UTF-8. JSON Lines records have one JSON object per line. CSV has a
header; blank numeric cells indicate unavailable or unmodeled evidence, not zero.
The file-level metrics count file-local views (no aggregate file roots or
cross-file graph edges); group metrics count the complete combined views.
Candidate relations and partial control-flow models retain their original status.
No displayed page, search or filter limits the archive. Use `manifest.json` for
entry hashes and counts and `snapshot.json` for authoritative complete evidence.

For local programmatic use, call `CodeAnalyzer(root).export_analysis_snapshot(
revision, binary_stream, snapshot_id=snapshot_id)`. The caller owns the output
stream and must discard incomplete output if writing fails. The web endpoint
`POST /api/source-scope/export` accepts `revision`, `snapshot_id`, and optional
`allow_historical` (boolean), and returns an attachment; it accepts no output
filesystem path. It uses an anonymous temporary local file and never uploads
source or artifacts to another service.

### IEEE 716-1989 declaration evidence (STD-05)

The explicit IEEE 716-1989 profile (introduced in revision 5) adds `standard_symbol_evidence`
to analysis and validation artifacts. The Coverage panel reports its counts and
includes its detail. It indexes recognized CONSTANT, TYPE, VARIABLE and procedure
names using source spans, including comma-separated variable names and semicolon
repetition. It uses the standard's case-sensitive, first-16-nonblank label identity
(§15.5); the original label is never truncated in the source. Program/module
preambles and procedure-local preambles are separate scopes. Direct named-type
references are looked up in the visible declaration prefix; GLOBAL/EXTERNAL
identity matches are only candidates within the same source. Duplicate declarations,
invalid local attributes/placement and EXTERNAL initialization produce diagnostics.

This is partial evidence, not a complete symbol table or type checker. Type and
initializer payloads, record members, formal parameters, complete main-preamble
ordering, other label-producing statements and general expression/reference
resolution remain pending. Unresolved references may depend on missing source;
external candidates do not establish type compatibility or cross-file linkage.
Generic dialect artifacts are unchanged. Source spans refer to private source;
retain the source revision and do not publish analysis evidence inadvertently.

### IEEE 716-1989 procedural operation evidence (profile revision 6)

The IEEE profile additionally recognizes selected signal, timer and exchange
statement envelopes (§§11–13, formal syntax §§18.4.4.6–8). The Coverage panel
and analysis/validation exports expose `standard_operation_evidence`: source
statement IDs, operation families, field spans and flat DO timing block records.
READ and RESET timer forms are distinguished from signal forms, and DO EXCHANGE
is not a DO timing block. DO SIMULTANEOUS and DO TIMED DIGITAL pair with END, DO
in the existing partial control grammar. Malformed selected envelope shapes
produce source-linked diagnostics. These records are evidence only: full field
productions, signal definitions, connection resolution, units, expressions,
allowed body contents, timer/event binding, protocol semantics and equipment
behavior are not validated. No hardware operations are executed. Generic
profiles are unaffected.

### IEEE 716-1989 grammar-informed syntax hierarchy (profile revision 7)

For the explicit IEEE profile, Detailed AST now uses the same source-linked
syntax-tree contract as the generic dialects but projects recognized program,
module, procedure, IF, WHILE, FOR and DO envelopes from the partial standard
grammar evidence. Statement IDs and their lexical token/group descendants are
preserved. Statement records include applicable outer/control, declaration,
operation and procedure-symbol evidence; THEN/ELSE membership is retained where
recognized. Unknown or malformed payloads remain in the tree rather than being
silently removed. Unclosed structures use the extent of their actual recovered
members; no closing statement is invented. The Source sequence lens continues
to show all statements in textual order. Select a graph node or table record
to inspect its source span using the existing source synchronization controls.

This is a partial grammar-informed AST, not complete IEEE grammar compliance.
Expression, type, signal-field and other pending productions still have lexical
representations. Branch membership is not an execution edge. Evidence records
remain separate from graph containment, and the generic candidate graph and
symbol artifacts are unchanged. The validation export reports the same tree
summary without exporting the additional tree's raw token text. No control-flow
or equipment behavior is certified.

### IEEE 716-1989 candidate control flow and dependencies (profile revision 8)

The IEEE profile supplies a partial Control flow view without requiring generic
control-flow configuration. The existing graph contract binds it to the same
source revision and syntax anchors as Detailed AST. Program and nonexternal
procedure regions are separate. Recognized IF/ELSE, WHILE and FOR envelopes
provide candidate branches, loop repetition and completion; bare LEAVE uses
recognized enclosing targets when modeled, and FINISH has a distinct terminal
candidate (not a procedure return). The model does not evaluate expressions or
prove reachability. Unsupported/malformed regions and statements stop at
unresolved nodes; unmodeled descendants remain accessible in Detailed AST.
Fragment entry, alternate entries, GO TO branch flags and inherited step
numbers, explicit LEAVE STEP, inter-region call/return execution, macro effects
and DO timing bodies remain unmodeled. Only selected normal-completion edges
are supplied for recognized operation envelopes; no hardware semantics apply.

Coverage includes `standard_transfer_evidence`, also present in the validation
artifact. PERFORM label candidates use source-local declaration identity and
require a preceding, uniquely identified procedure definition; parameter
compatibility, full scope rules and external bindings are not certified.
Direct named-type and GLOBAL/EXTERNAL identity candidates are also represented.
These dependencies appear as unverified, non-execution associations between
source statements in the ATLAS candidates graph. Missing, ambiguous, malformed
or unsupported transfers are retained as evidence rather than guessed links.
No actual source or hardware execution occurs. Generic dialects are unchanged.

### IEEE 716-1989 reviewed-group associations (profile revision 9)

Select IEEE 716-1989 and review a multi-file source scope before running group
analysis. The standard profile now enables explicit GLOBAL/EXTERNAL candidate
matching by default; it does not use generic reference introducers. The ATLAS
candidates graph and file-level system graph expose cross-file candidates, and
Relationship Evidence includes standard declarations, source-local procedure
and named-type candidates, and external/global candidates. Selecting an endpoint
locates its declaration label in the original retained source. The group
artifact records case-sensitive, space-insensitive significant label identities
(§15.5), kind, scope, source revision and every eligible alternative. A local
candidate suppresses remote fallback; suppressed alternatives and kind conflicts
are retained in the detailed evidence. Failed/stale files do not contribute
endpoints; incomplete coverage never establishes absence or uniqueness.

GLOBAL/EXTERNAL procedure definitions are candidates under §6.7; PERFORM's
source-local link to an explicit external procedure declaration is separate
from the candidate association to a GLOBAL definition in another file. These
are not verified call/return edges. Reviewed-scope coverage is not proof of a
complete test program, INCLUDE relationships, module membership, valid preamble
ordering, matching types or parameter signatures. No implicit cross-file name
lookup or execution is supplied. Generic dialects retain their existing policy.

### IEEE 716-1989 coverage and reviewed-source checks (profile revision 11)

The Coverage panel includes `standard_coverage_ledger` in analysis and
validation JSON. It maps implemented evidence, outstanding requirements,
standard section references and authored regression test modules. This is a
section-level implementation audit, not an exhaustive production inventory or a
record of test execution. No row asserts complete grammar conformance. The
existing generic modes do not emit this ledger.

For local, independent reference checking, prepare a reviewed JSON manifest and
run from the repository root:

```bash
python -m code_analyzer.language_providers._atlas_engine.reviewed_validation /path/to/reviewed/sources /path/to/manifest.json
```

The manifest schema is `code-analyzer.atlas.reviewed-corpus@1`, with `profile`
set to `ieee-716-1989`, `profile_revision` set to `11`, and a nonempty `cases`
array. Each case requires a normalized relative POSIX `path`, lowercase SHA-256
of the reviewed file bytes (`sha256`, obtainable locally with `sha256sum`),
`origin` (`authored_fixture` or `user_supplied_real_source`), `reference`
(identifying independent expectations), optional `encoding` (default `auto`),
and nonempty `checks`. Each check specifies a `path` array of validation JSON
keys or nonnegative list indices, an exact JSON `expected` value, and a `basis`
explaining the reference. For example, a three-statement reviewed fixture could
include this check (not an expectation for arbitrary ATLAS source):

```json
{"path": ["summary", "statement_count"], "expected": 3, "basis": "Manual count of the three statements in the reviewed fixture"}
```

Checks can address per-file summary, diagnostics, statement records and standard
structural, symbol, operation and transfer evidence. The checker reads each
selected source once, verifies its hash and reports missing results, mismatches,
encoding uncertainty and stale or missing sources. It rejects traversal and
symlink source paths. Run against a stable, locally controlled directory;
concurrent hostile filesystem mutation is not a supported environment. Reports
can contain private identifiers and expected/actual values. Keep them local.
Exit status zero means only that the explicitly declared expectations matched;
nonzero means mismatches, blocked cases or invalid input. Neither source
provenance nor independently authored expectations can be authenticated by the
checker. Unlisted sources, unasserted productions and group-level semantic
relationships remain outside its validation scope.

**Acceptance uses independently reviewed, standard-derived authored fixtures.**
Proprietary or operational ATLAS source files are not required and must not be
requested as a prerequisite. Develop positive and negative cases with explicit
IEEE section/production references and independently specified expected results.
Do not generate reference expectations by running the parser under test. Review
coverage of each grammar production and validate cross-file group artifacts
separately before claiming conformance. Vendor dialects remain separate profiles.
No source execution or external communication is involved.

### Parallel source group analysis (STD-11)

The source scope panel offers a **CPU workers** input for reviewed group analysis.
Select a positive integer; 1 (default) uses the existing serial path. Values
above 1 request separate local CPU processes, bounded by the number of files and
available logical CPUs (process affinity where supported). The group API accepts
an optional integer `workers` alongside `scope`, `selection_id` and `dialect`.
The execution setting is not part of the scientific artifact or revision.
Workers parse independent ATLAS or Python files; graph merging, source revision
and membership rechecks, cross-file resolution and index persistence remain in
the parent. Results retain manifest order. No automatic retry or silent serial
fallback occurs on a worker pool failure. Independent standalone single-file
parsing remains serial. Process startup, result transfer, memory and sequential
aggregation overhead can outweigh gains for small groups. Choose worker counts
that leave resources for other jobs. No GPU support is introduced for parsing;
profiling of single-file parsing, aggregation, indexing and multi-job resource
coordination remains pending. No file-count or source-size ceiling is imposed.

### ATLAS standard edition extension (STD-12)

The in-tree `StandardProfile` registry and `StandardBackend` interface in
`code_analyzer/language_providers/_atlas_engine/standard_profiles.py` are the
extension point for new verified standard editions. An edition must explicitly
provide its reference, revision, terminators, metadata, lexer, inventory,
grammar evidence, syntax projection, candidate graph evidence, flow and group
resolution hooks. These are trusted source-code adapters, not user-loadable
plugins. Reuse of any edition rule must be justified against the new reference.
No external code or grammar is loaded from the dialect selector.

Before making a new edition selectable, obtain and review its authoritative
specification, implement and validate its supported productions, document
remaining gaps, and test positive/negative authored standard-derived fixtures,
source mapping, analysis/validation parity, cross-file policies and serial/
parallel consistency. Real proprietary ATLAS source files are not required.
Update any edition-specific coverage presentation and reviewed-corpus checks
for the new edition rather than assuming the 1989 artifact fields apply.
The current reviewed-corpus manifest validator remains specific to 716-1989.
This framework-only change retains profile revision 11 because the existing
IEEE analysis and validation artifacts are unchanged.

### Canonical group export

After analyzing a reviewed source group, select **Canonical JSON** under
Structured analytical export. The file contains the complete retained snapshot,
source text, a snapshot digest and the export-time index verification status.
Use Structured ZIP for the snapshot plus derived tables. Historical or partial
evidence requires the explicit export option.

To check a downloaded JSON file locally from the project environment, run

```bash
python -m code_analyzer.canonical_export ~/Downloads/code-analysis-SNAPSHOT_ID.json
```

The check verifies snapshot integrity and internal identity. It cannot establish
the exporter's identity or current source freshness. Treat exports as private
source material.
