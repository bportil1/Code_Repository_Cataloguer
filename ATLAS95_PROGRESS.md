# ATLAS95 progress ledger

## ATLAS95-00 — baseline audit

Status: audit delivered; no runtime behavior changed. Baseline: supplied
Code_Repository_Cataloguer-main(2).zip, 2026-12-21. No remote access.

| Component | Observed baseline | Rework disposition |
|---|---|---|
| web/templates/report.html; web/static/atlas.js | Generic dollar default | Change only when a usable 1995 backend exists |
| _atlas_engine/standard_profiles.py | 1989 executable; 1995 planned/nonselectable | Keep registry; implement independent reviewed 1995 backend |
| _atlas_engine/lexer.py | Generic configurable scanner | Preserve generic behavior |
| _atlas_engine/lexer_716_1989.py | Column-one B/C commentary recognized between statements | Review against 1995 clauses 3.2, 15.3.2 and formal syntax; preserve distinct B semantics |
| _atlas_engine/parser.py; hierarchy.py | Trivia omitted from significant syntax nodes; token and punctuation hierarchy | Preserve lossless source; add distinct CST and typed AST |
| _atlas_engine/grammar_716_1989.py; control_716_1989.py | Partial outer and control envelopes | Review production by production |
| _atlas_engine/syntax_716_1989.py | Envelope projection retains lexical payloads | Replace payload placeholders with grammar-derived nodes in new profile |
| _atlas_engine/symbols_716_1989.py; operations_716_1989.py; transfers_716_1989.py | Partial candidate evidence | Retain as legacy; derive new semantic evidence from typed grammar |
| _atlas_engine/coverage_716_1989.py | Section-level ledger, zero verified production rows | Create separate production-level 1995 ledger |
| atlas_standard_flow.py; atlas_standard_group.py | Existing partial flow and group analysis | Reuse contracts, verify new semantics independently |
| python_syntax.py | Native ast.parse and ast.iter_fields | Preserve; use as analytical parity reference |

Paths above are relative to code_analyzer (engine and python_syntax.py under
language_providers). The supplied 1995 standard clause 15.3.2.4 distinguishes
C commentary from B branch destination commentary and requires flag placement
in column one. Clause 18.6 is the formal syntax inventory; clause 2.2 governs
precedence. Do not treat 1989 clause numbering or behavior as 1995 evidence.

Synthetic reproduction: generic dollar mode emits individual comment words
as identifiers and syntax nodes; explicit 1989 mode emits one comment token
and excludes it from significant syntax. The existing 1989 AST still exposes
lexical payloads. This reproduces a possible cause, not the user's live state.
The 1989 comment token is not a dedicated comment node in the hierarchy.

Baseline focused tests: 30 passed, 1 skipped (STD02, STD07, STD12).
No live browser, PAH integration, real-source or 1995 conformance verification.
Next: ATLAS95-01 production inventory and coverage ledger.

## ATLAS95-01 — formal rule inventory

Status: initial inventory delivered; independent review pending. Extracted 426
unique rule headers from clause 18.6 (printed pages 468–518, numbered syntax
lines 1–2687), spanning all 21 subsections. The separate 1995 ledger records
rule names and source locators only, not grammar bodies. All rows start pending;
no 1989 evidence is inherited. Header extraction is not proof of completeness:
reconcile against clause 18.7 and review individual productions, dependencies,
semantic restrictions and positive/negative fixtures before marking verified.
Clause 2.2 precedence applies. No runtime dialect changes. Next: ATLAS95-02.

## ATLAS95-02 — dialect architecture

Status: separate 1995 lexical bootstrap implemented; grammar and semantic
passes pending. The web selector defaults to the explicitly partial 1995
profile. The Python API retains its generic default for compatibility.
The 1989 and generic profiles remain independently selectable. The 1995
backend does not inherit 1989 grammar, flow or cross-file resolution.
Initial column-one C/B commentary is preserved, with B flag retained
lexically. Full flag association, statement layout, recovery and lexical
verification remain in ATLAS95-03–05. No typed AST or conformance claim.
Next: ATLAS95-03 — comment recognition and boundary verification.

## ATLAS95-03 — flagged commentary and boundaries

Status: incremental scanner correction and synthetic regression delivered;
ATLAS95-04 fixed-field/flag-target semantic verification remains pending.
IEEE 716-1995 §15.3.2.4 distinguishes flag-column C commentary (ignored in
translation) from standalone B branch-destination flags with commentary; the
B flag must be retained for subsequent control-flow analysis, not silently
discarded. The scanner consumes a C/B commentary statement atomically to its
first dollar terminator, including physical newlines; only B is represented as
a separate flag token. Missing terminators produce a full-span lexical error.
Comments inside an executing statement are not inferred from their spelling.
Tests cover LF/CRLF, multi-line comments, source offsets, B identity, stacked
C comments, false-positive prevention, missing terminators and premature '$'.

This phase does NOT claim to validate the following statement number/verb for B,
flag stacking, full fixed-field grammar, or typed AST. Those are subsequent
sprints. No 1989/generic/Python behavior is changed.
Next: ATLAS95-04 statement fields and boundary recognition.

## ATLAS95-04 — statement-field projection and diagnostics

Status: initial field lexer delivered. Edition-specific observations capture
first-column flag, six-character statement number (full, step-only or blank),
verb candidate, separator count, terminator, exact source span and comment
statement type. Malformed fixed fields and missing termination receive explicit
diagnostics; B commentary is tracked to its next executable destination.
These are lexical observations, not grammar validation, step resolution,
valid procedural placement or declaration/control semantics. No 1989, generic
or Python behavior changes. Next: ATLAS95-05 language-component lexer.

## ATLAS95-05 — language component lexer (partial, source-preserving)

Status: delivered. The IEEE 716-1995 scanner now recognizes digital-number
lexemes B'...', O'...', and X'...' as atomic numeric tokens with base-specific
alphabet validation (§15.2); C'...' and C   '...' character strings as atomic
string tokens (§15.10.1); and apostrophe-delimited labels as individual
string tokens (§15.5). Decimal integer/fixed/exponent lexical recognition
follows §15.2, leaving unary signs as separate operator tokens for future
contextual grammar resolution. Unterminated typed literals stop before `$` or
physical line breaks, preserving statement recovery and accurate source spans.

The token schema has not been changed: digital numbers use NUMBER, character
strings and labels use STRING. Grammar-driven classification of label roles,
dimension and unit syntax, extended labels, contextual descriptors, complete
operator grammar, and full lexical/conformance coverage remain pending. This
sprint does not confer semantic validity on any statement. 1989/generic/Python
paths are unchanged. Synthetic tests validate round-trip fidelity, diagnostics,
line/offset preservation and non-regression against prior ATLAS95 work.
Next: ATLAS95-06 formal grammar infrastructure.

## ATLAS95-06 — formal grammar infrastructure (partial)

Status: delivered on reconstructed ATLAS95-05 baseline. A dedicated
`grammar_716_1995.py` implements source-anchored terminal, sequence, ordered
alternative, and optional matching. Four explicitly registered §18.6.2 unit
boundary productions (formal lines 34–52) are matched only when the complete
significant statement is consumed; program-name is optional, module-name
required. Matches preserve named source spans, rule identity, section and
formal-line provenance. The 1995 backend exports `standard_formal_grammar`
evidence; unknown statements remain `production_pending`, unmatched boundary
shapes are not silently accepted, and no 1989/generic fallback occurs.

This is a foundation, NOT full IEEE 716-1995 grammatical validation. Fixed
field validity, semantic unit pairing, name constraints, full expressions,
recursive/repeated rules, formal-rule completeness, CST and typed AST are
not asserted. The 426-row grammar coverage ledger remains at zero verified
productions; shape matching is deliberately insufficient for verification.
Existing Python, generic and 1989 paths are not intentionally altered.
Focused synthetic tests and regression tests pass. Live UI/PAH unverified.
Next: ATLAS95-07 lossless concrete syntax tree.

## ATLAS95-07 — lossless concrete syntax projection

Status: delivered on reconstructed ATLAS95-06 baseline. Added the edition-specific
`cst_716_1995.py` source-preserving CST projection, exported as
`standard_concrete_syntax` through the 1995 backend. It separates statement
source envelopes, top-level major-field separators, nested punctuation groups,
commentary statements and terminators, retaining exact leaf order and source
spans. Six-character fixed-field observations are metadata, not duplicated
source-bearing nodes. Reconstruction checks fail closed on mismatch.

The CST is a lexical/concrete tree, not a grammar-validated AST. It neither
asserts statement-family grammar nor implies execution or test semantics.
Grammar coverage remains at zero fully verified productions; the four boundary
shape recognizers are unchanged. Python, generic and 1989 paths are not
intentionally modified. Synthetic tests cover full text reconstruction,
trivia, LF/CRLF, flagged commentary, grouped commas, incomplete statements,
fixed-field metadata and backend export. Browser/PAH integration unverified.
Next: ATLAS95-08 typed AST architecture.

## ATLAS95-08 — typed AST contract and initial boundary nodes

Status: partial implementation delivered. `typed_ast_716_1995.py` adds an
edition-specific typed AST source, exported as `standard_typed_ast`. The four
exact grammar-recognized BEGIN/TERMINATE PROGRAM/MODULE boundary shapes receive
typed nodes, named source-span-backed capture children, and stable identities.
Unsupported executable statements are explicit `unparsed_statement` opaque
nodes; commentary remains in the lossless CST and is excluded from executable
AST nodes. Existing shared `code-analyzer.syntax-tree@1` projection now uses
this typed AST rather than the old per-token lexical hierarchy for the 1995
profile. No inference from unknown statement syntax, 1989 fallback, scope,
program/module block pairing, semantic analysis, control-flow or conformance
claims. The AST is deliberately shallow until ATLAS95-09+ grammar families.
Synthetic contract, capture span and negative tests added. Browser/PAH not
verified. Next: ATLAS95-09 program and module structure.

## ATLAS95-09 — top-level program/module containment

Status: incremental structural AST containment implemented (§§3.1.1–3.1.2, 4.1).
Matched BEGIN/TERMINATE statements create a typed program_structure or
module_structure enclosing opaque interior statements. Boundary names are
compared exactly, including optional program names. Unmatched, mismatched,
nested, and unclosed boundaries produce explicit structural diagnostics with
source spans; no nested program/module is silently inferred. Source order and
source spans remain anchored to the source-verified CST. Comments remain CST
trivia when represented as independent parser statements. A mixed-LF/CRLF
commentary case following a terminated statement can be absorbed into the
next parser statement by the existing source segmentation; its boundary pairing
is consequently not recognized, and must be corrected in the lexer/parser
integration rather than silently hidden. This is not complete preamble/procedural grammar, cross-file pairing,
semantic scope, or IEEE conformance. Synthetic tests and focused regression
recorded separately. Next: ATLAS95-10 preamble structure.

## ATLAS95-10 — main preamble structure and comment boundaries

Status: provisional program/module preamble grouping implemented for §§6.1.1–6.1.2,
formal lines 58–73. Ordered head candidates cover INCLUDE (program only),
EXTEND, REQUIRE, ESTABLISH, then the shared DEFINE/DECLARE/IDENTIFY group.
The AST exposes preamble containers, candidate statements and source-spanned
keyword children. Ordering observations are warnings until full statement
productions are available. Empty module preambles are represented explicitly.
A DEFINE candidate stops grouping because its body may be a multi-statement
structure. Procedure pairing and local preambles (§6.2) remain pending.

The 1995 parser now separates terminated C/B commentary envelopes before the
following executable statement. This corrects boundary pairing after comments
with LF and CRLF line endings. Parser statement counts now include separately
retained commentary envelopes in this profile. The CST remains lossless and
B commentary remains distinct from C commentary.

These are head-based structural candidates. Statement bodies, local scope,
declaration attributes, complete formal grammar and semantics remain unverified.
The 1989 and generic profiles retain their default segmentation. Focused synthetic
tests cover grouping, ordering, empty preambles, DEFINE deferral, source spans
and comment boundaries. Browser/PAH acceptance remains unverified.
Next: ATLAS95-11 declarations and data types.

## ATLAS95-11 — declarations and data types

Status: partial §6.3 / §18.6.3 syntax implemented. Supported DECLARE
CONSTANT, TYPE and VARIABLE forms produce source-spanned binding, label, type,
attribute and initializer nodes. Multiple bindings and variable names are
represented separately. The subset includes scalar and predeclared types,
named type references, enumeration and simple connection lists, subranges,
arrays, strings, records and files. Nested and repeated initializers are
represented structurally.

The formal-grammar artifact records subset recognition and retains a reason
when a DECLARE shape is unsupported. Unsupported or incomplete declarations
remain opaque in the AST. The CST remains the source reconstruction authority.
Declaration nodes retain their preamble parent when grouped there.

This pass does not resolve identifiers, validate scope or GLOBAL/EXTERNAL
relationships, check type compatibility, evaluate initializers or establish
full §6.3 conformance. Complex connection names and additional constant forms
remain pending. Local procedure preambles depend on procedure structure work.
The coverage ledger remains at zero fully verified productions.

Focused synthetic tests cover supported forms, malformed and unsupported
shapes, nested types, source spans, JSON export and separate unit parents.
Browser/PAH acceptance remains unverified. Next: ATLAS95-12 procedure definitions.

## ATLAS95-12 — procedure definitions

Status: partial §§6.6.1–6.6.5 and 14.26 syntax and containment implemented.
DEFINE procedure headers preserve the label, optional GLOBAL/EXTERNAL and
TIMED DIGITAL attributes, formal parameter groups and RESULT parameters.
Parameter types reuse the ATLAS95-11 type parser. Matching END and in-body
LEAVE statement shapes receive source-spanned nodes.

Procedure structures are paired within a program/module. Initial DECLARE
statements form a local preamble and reuse declaration nodes. Diagnostics
cover name mismatches, missing END, nested definitions, nonempty EXTERNAL
bodies, entry flags in bodies, late declarations and disallowed local
GLOBAL/EXTERNAL attributes. Unsupported headers remain opaque. Pairing does
not cross unit boundaries.

This pass does not resolve procedure references, check parameter uniqueness
or compatibility, interpret PERFORM, validate procedural statements or
analyze control flow. Nested definitions are retained for recovery and
diagnosed. Other DEFINE families remain pending. Coverage remains partial,
with zero fully verified productions.

Synthetic tests cover source spans, parameter groups, local declarations,
recovery and separate units. Browser/PAH acceptance remains unverified.
Next: ATLAS95-13 requirements and inclusion.

## ATLAS95-13 — requirements and inclusion

Status: partial §§6.7–6.8 syntax implemented. INCLUDE recognizes ATLAS and
NON-ATLAS module names. Simple REQUIRE forms capture attributes, requirement
labels, resource kind, characteristic candidates and noun words. Source spans
and existing preamble parents are retained in the typed AST.

Complex CONTROL, CAPABILITY, LIMIT and CNX fields remain opaque. Module loading,
cross-file resolution, requirement matching and resource semantics remain
pending. No external files are opened by this pass. Focused synthetic tests
cover supported forms and unsupported suffix recovery. Full conformance and
browser/PAH acceptance remain unverified.
Next: ATLAS95-14 signal definitions.

## ATLAS95-14 — signal definitions

Partial §6.5 DEFINE signal field envelopes and empty-parenthesis placeholders
are projected with source spans. Recognized definitions allow main preamble
grouping to continue. Field grammar, dimensions, connections, substitution and
semantic validation remain pending. Unbalanced fields remain opaque.
Focused synthetic tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-15 events and timers.

## ATLAS95-15 — events and timers

Partial IDENTIFY syntax for §§6.10–6.15 adds timer characteristic envelopes,
manual intervention, occurrence counts, simple timer-based events, interval
references and indicator bindings. Source spans and original CST are retained.
Signal-based events, gate fields, complex time quantities, interval durations
and timing semantics remain pending. Characteristic and dimension candidates
are unvalidated. Focused synthetic tests pass. Browser/PAH acceptance remains
unverified. Next: ATLAS95-16 digital configurations.

## ATLAS95-16 — digital configurations

Partial §6.16 syntax projects digital configuration, source and sensor
definitions, SAME AS references and source-preserved specification candidates.
Configuration END labels are paired contextually with their DEFINE label.
Complex logic levels, timing, connection and format fields remain unvalidated.
Focused synthetic tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-17 extensions and protocols.

## ATLAS95-17 — extensions and protocols

Partial §§6.17–6.18 statement envelopes identify extension families and
BUS PROTOCOL definitions with source spans. Definition fields remain opaque
candidates. Modifier, connection, databus and protocol field grammar and
semantic validation remain pending. Focused synthetic tests pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-18 complex signal definitions.

## ATLAS95-18 — complex signal definitions

Partial §6.21 DEFINE and SPECIFY envelopes project complex signal structures,
characteristics, function, component and conditioning candidates. END labels
are paired contextually and mismatches diagnosed. Detailed field grammar,
function semantics and reference resolution remain pending. Focused synthetic
tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-19 procedural structure.

## ATLAS95-19 — procedural structure

Partial §7 main procedural containers are projected for program and procedure
bodies. Recognized leading verbs annotate candidate statement families.
Opaque statements remain visible after the first recognized procedural head.
Detailed statement grammar, nested control structures and execution order
remain pending. Family labels are provisional where verbs are ambiguous.
Focused synthetic tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-20 expressions and calculations.

## ATLAS95-20 — expressions and calculations

Partial §8.1 CALCULATE syntax projects assignments, reference selectors,
grouping, unary and binary expressions and selected function candidates.
Operator binding follows Table 8-1 for the supported operators, with
left-to-right evaluation at equal precedence. Source spans are retained.
Type checking, function signatures, conditions, COMPARE and full expression
coverage remain pending. Focused synthetic tests pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-21 input/output.

## ATLAS95-21 — input/output

Partial §§9.1–9.4 syntax projects simple INPUT/OUTPUT, file references,
output formatting and file-access statement candidates. Expression and
reference nodes reuse the calculation parser. Typed/untyped file distinctions,
file-position expressions, input formats and full I/O semantics remain pending.
No files are accessed by this analysis. Focused synthetic tests pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-22 conditional structures.

## ATLAS95-22 — conditional structures

Partial §10.1 syntax projects IF conditions, THEN and ELSE segments, END IF
and LEAVE IF candidates. Nested conditionals are grouped within procedural
structures. Duplicate ELSE, unmatched boundaries and unclosed IF structures
receive diagnostics. Expressions reuse the ATLAS95-20 parser.

Condition semantics, STEP target resolution, message validation and control-flow
edges remain pending. Focused synthetic tests pass. Browser/PAH acceptance
remains unverified.
Next: ATLAS95-23 iterative structures.

## ATLAS95-23 — iterative structures

Partial §§10.2–10.3 syntax projects WHILE and FOR headers, range-form
FOR bounds and optional BY, LEAVE boundaries and END messages. IF, WHILE
and FOR now share a nesting pass within each main procedural structure.
Mismatched boundaries and unclosed structures receive diagnostics.

Explicit FOR value lists, STEP target resolution, data-store validation,
loop execution semantics and control-flow edges remain pending. Synthetic
fixtures cover mixed nesting, recovery, optional increment and source
round trips. Browser/PAH acceptance remains unverified.
Next: ATLAS95-24 control transfers.

## ATLAS95-24 — control transfers

Partial §§10.4–10.6 syntax projects GO TO STEP numbers, PERFORM procedure
references with optional TIMED DIGITAL, arguments and result targets, and
FINISH statements. Supported forms retain source spans and participate in
the existing nested procedural AST. Unsupported shapes remain opaque.

Step and procedure target resolution, argument type checking, execution
semantics and control-flow edges remain pending. Synthetic fixtures cover
nested transfers, timed and simple calls, malformed forms and source
round trips. Browser/PAH acceptance remains unverified.
Next: ATLAS95-25 single-action signal operations.

## ATLAS95-25 — single-action signal syntax

Partial §11.2 projection recognizes named event lists, DISABLE EVENT ALL,
and named complex-signal references in ENABLE/DISABLE statements. SETUP,
CONNECT, DISCONNECT, ARM, FETCH, CHANGE and RESET currently retain balanced
field envelopes as explicitly named candidates. Existing file-access
ENABLE/DISABLE forms remain separate.

Noun, characteristic, connection and event-field grammars and reference
resolution remain pending. Candidate envelopes do not establish conformance.
Synthetic tests cover nesting, malformed fields, file-access compatibility
and source round trips. Browser/PAH acceptance remains unverified.
Next: ATLAS95-26 multiple-action signal operations.

## ATLAS95-26 — multiple-action signal syntax

Partial §11.3 projection retains statement envelopes for APPLY, REMOVE,
MEASURE, MONITOR, VERIFY, READ and INITIATE. Parenthesized headers and
top-level fields preserve source spans and balanced nested parentheses.
REMOVE ALL is represented separately. Unsupported or unbalanced forms
remain opaque.

These are candidate field envelopes. Detailed characteristic, noun,
connection and evaluation grammars, reference resolution and semantic
validation remain pending. Synthetic tests cover nesting, malformed forms
and source round trips. Browser/PAH acceptance remains unverified.
Next: ATLAS95-27 digital operations.

## ATLAS95-27 — digital statement envelopes

Partial §11.4 static projection retains STIMULATE, SENSE and PROVE
statement envelopes, optional WHEN and SENSE-WINDOW fields, and ON
field candidates. Balanced nested fields preserve their source spans
and participate in the procedural AST.

Digital value, array-range, timing and connection grammars and semantic
validation remain pending. These candidates do not establish conformance
or execute digital operations. Synthetic tests cover nesting, malformed
fields and source round trips. Browser/PAH acceptance remains unverified.
Next: ATLAS95-28 timing and concurrency.

## ATLAS95-28 — timing and concurrency

Partial §12 static syntax projects READ TIMER, RESET TIMER and WAIT FOR
statements. DO SIMULTANEOUS and DO TIMED DIGITAL headers and END DO
are grouped within procedural segments, with diagnostics for unmatched
or unclosed DO boundaries. Timing fields remain source-anchored candidates.

Time-quantity, scheduling, concurrency and timer reference semantics remain
pending. No timing or concurrent tasks are executed. Synthetic tests cover
timer forms, nested DO structures, recovery and source round trips.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-29 databus operations.

## ATLAS95-29 — databus syntax envelopes

Partial §13 static projection identifies DO EXCHANGE, UPDATE/FETCH
protocol and exchange forms, and exchange-configuration boundary statements.
Fields retain source spans as candidates, with balanced parentheses.
Existing timing and file-access forms remain distinct.

Protocol parameters, device and data fields, reference resolution and
semantic validation remain pending. No bus access is performed. Synthetic
tests cover nesting, malformed forms and source round trips.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-30 fields and subfields.

## ATLAS95-30 — fields and subfields

Partial §14 annotations identify selected field families by leading
keywords within existing candidate fields. Source spans and parent
identities are preserved. Unknown fields remain unchanged.

These annotations use prefixes only. Complete subfield productions,
value validation, modifiers and noun resolution remain pending.
Synthetic tests cover source spans and round trips. Browser/PAH
acceptance remains unverified.
Next: ATLAS95-31 nouns and modifiers.

## ATLAS95-31 — nouns and modifiers

Partial §16–17 vocabulary annotations identify selected noun and modifier
keywords inside existing candidate fields. Quoted names remain untouched.
Annotations preserve source spans and are marked as candidates.

The vocabulary is intentionally incomplete. User-defined names, suffixes,
contextual interpretation and full field validation remain pending.
Synthetic tests cover multiword names, quoted text and source round trips.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-32 formal grammar reconciliation.

## ATLAS95-32 — formal grammar reconciliation

Adds a source-specific reconciliation report matching observed production
names to formal rule locators. Unmatched observations remain visible.
Partial observations never promote a rule to verified conformance.
The existing inventory remains unchanged.

The report measures observed shapes, not complete grammar coverage.
Synthetic reconciliation tests pass. Independent conformance review
and browser/PAH acceptance remain unverified.
Next: ATLAS95-33 symbol table.

## ATLAS95-33 — symbol table

Adds a structural declaration inventory for recognized labels within
program, module and procedure scopes. Symbols retain AST links and source
spans. Repeated names in the same structural scope receive warnings.

Visibility, namespace rules, external linkage and reference resolution
remain pending. Duplicate warnings are candidates for review.
Synthetic tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-34 scope and lifetime.

## ATLAS95-34 — scope and lifetime

Adds structural scope-chain lookup for data-reference candidates.
Nearest-scope matches, ambiguities and unresolved references are reported
with AST links. Visibility, linkage, namespace rules and runtime storage
duration remain unverified. Synthetic lookup tests pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-35 type and dimension analysis.

## ATLAS95-35 — type and dimension analysis

Adds a declared-type inventory linked to symbols and AST nodes, including
nested type structure. Literal array bounds are checked for reversed order.
Type compatibility, dimension algebra, named-type resolution and runtime
checks remain unverified. Synthetic tests pass. Browser/PAH acceptance
remains unverified.
Next: ATLAS95-36 expression semantics.

## ATLAS95-36 — partial semantic validation

Adds conservative expression-family inference for selected literal,
arithmetic, boolean and comparison forms. Unknown references and functions
remain unknown. Family mismatches receive review warnings.

Full operator signatures, assignment compatibility, dimensions, function
semantics and standards conformance remain unverified. Synthetic tests pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-37 control-flow graph.

## ATLAS95-37 — control-flow graph

Adds partial per-procedural-structure graphs with entry and exit nodes,
conditional branches, loop edges, FINISH and uniquely matched GO TO steps.
Unresolved transfers and concurrency are reported for review.

Execution semantics, LEAVE and PERFORM resolution and concurrent ordering
remain unverified. Graphs are structural candidates. Synthetic tests pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-38 procedure call graph.

## ATLAS95-38 — procedure call graph

Adds a partial call graph for PERFORM statements and local procedure
definitions. Calls retain source spans, candidate targets and unresolved
or ambiguous status. Only unique same-unit matches produce edges.

External linkage, visibility, parameter compatibility and dynamic
execution remain unverified. Synthetic tests pass. Browser/PAH
acceptance remains unverified.
Next: ATLAS95-39 data-flow analysis.

## ATLAS95-39 — data-flow graph

Adds partial reaching-definition analysis over structural control-flow
graphs. Explicit assignment targets generate definitions, and candidate
references link to reaching definitions. Unmatched uses are reported.

Name matching does not resolve aliases or scopes. Statement-internal
ordering, procedure effects and non-assignment writes remain unmodeled.
Synthetic tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-40 per roadmap.

## ATLAS95-40 — signal dependency graph

Adds static named-reference candidates for signals, events and timers.
Unique same-unit matches produce edges. Ambiguous and unresolved references
remain visible. Scope linkage and signal semantics remain unverified.
Synthetic tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-41 resource relationship graph.

## ATLAS95-41 — resource relationship graph

Adds named file-resource candidates and read, write, enable and disable
relationships from the typed AST. Names are grouped within source units.
Physical file binding, aliasing and runtime access remain unverified.
Synthetic tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-42 timing and event graph.

## ATLAS95-42 — timing and event graph

Adds static relationships between timing/event statements and named
timer or event reference candidates. Ambiguous and unresolved references
remain visible. Scheduling, temporal order and runtime occurrences
remain unverified. Synthetic tests pass. Browser/PAH acceptance remains
unverified.
Next: ATLAS95-43 databus relationship graph.

## ATLAS95-43 — databus relationship graph

Adds source-anchored statement relationships to named configuration
candidates within each unit. Nonliteral configuration fields remain
unresolved. Protocol semantics and runtime binding remain unverified.
Synthetic tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-44 cross-file resolution.

## ATLAS95-44 — cross-file resolution

Adds explicit multi-source candidate lookup through the 1995 backend.
Only GLOBAL and EXTERNAL declaration candidates in other supplied sources
are considered for unresolved data references. Ambiguities remain visible.
No filesystem discovery or external access is performed.

Linkage compatibility and visibility remain unverified. Synthetic tests pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-45 directory-level analysis.

## ATLAS95-45 — directory-level analysis

Adds analyze_1995_directory for an explicitly selected local directory.
It selects .as, .atl and .atlas sources, optionally recurses, skips
symlinks and aggregates cross-file candidates. Source paths are relative
to the selected directory. No file-size cap is imposed by this API.

This is an engine API. UI integration, linkage verification and large
directory performance remain pending. Synthetic tests pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-46 unified program representation.

## ATLAS95-46 — unified program representation

Combines explicitly supplied 1995 artifacts into a source-qualified graph
of AST containment, structural control flow and cross-file candidates.
Directory analysis includes this representation. IDs are qualified by source
to prevent collisions. Unresolved cross-file references remain visible.

The representation is partial. Semantic linkage and Python/ATLAS parity
remain unverified. Synthetic tests pass. Browser/PAH acceptance remains
unverified.
Next: ATLAS95-47 Python/ATLAS analytical parity.

## ATLAS95-47 — Python/ATLAS analytical parity

Adds provider-neutral syntax contract auditing and comparison for Python
and ATLAS trees. Checks IDs, roots, parent cycles and source bounds, and
reports syntax-role counts. Synthetic fixtures exercise both providers.

Contract parity does not establish semantic equivalence. Cross-language
behavioral fixtures and browser/PAH acceptance remain pending.
Next: ATLAS95-48 canonical graph integration.

## ATLAS95-48 — canonical graph integration

Adds a revision-bound shared graph-view projection for the partial 1995
program representation. The single-file analysis response exposes
program_graph_view alongside existing syntax and candidate views.
Source anchors retain local node IDs and spans. Structural and control
relationships remain explicitly distinguished.

The view is available in the response. UI lens selection and browser/PAH
acceptance remain unverified. Synthetic integration tests pass.
Next: ATLAS95-49 hierarchical program overview.

## ATLAS95-49 — hierarchical program overview

Adds a structural overview of units, preambles, procedures and nested
control segments. Each container records direct statement-kind counts
and child containers. The single-file response exposes a revision-bound
overview_graph_view with source anchors in the shared graph format.

Overview coverage remains partial. UI lens selection and browser/PAH
acceptance remain unverified. Synthetic tests pass.
Next: ATLAS95-50 detailed AST viewer.

## ATLAS95-50 — detailed AST viewer

The single-file viewer defaults to Detailed AST for the 1995 profile.
Syntax selection now offers parent and child navigation, including field
names and indexes. Navigation reuses the existing graph selection and
revision-checked source highlighting. Existing graph lenses remain available.

JavaScript syntax checks and focused Python tests pass. Live browser/PAH
acceptance remains unverified.
Next: ATLAS95-51 comment visualization.

## ATLAS95-51 — comment visualization

Adds source-anchored C and B commentary records from the lossless CST.
Multiline commentary remains a single record with its original text.
Branch comments retain the following statement ID when available.

The analysis overview exposes a collapsible Comments panel. Selecting a
comment verifies the source revision before highlighting its span.
Synthetic tests and JavaScript syntax checks pass. Browser/PAH acceptance
remains unverified.
Next: ATLAS95-52 subtree extraction.

## ATLAS95-52 — subtree extraction

Adds structural subtree extraction with original IDs, root parent metadata
and optional source excerpt. The Detailed AST inspector offers JSON export
of the selected subtree with source identity and spans.

Exports retain syntax candidates and do not establish semantic closure.
JavaScript syntax checks and synthetic tests pass. Browser/PAH acceptance
remains unverified.
Next: ATLAS95-53 semantic graph lenses.

## ATLAS95-53 — semantic graph lenses

Adds shared graph-view projections for data flow, procedure calls, signal
dependencies, file resources, timing/events and databus candidates.
The single-file view selector exposes these lenses for the 1995 profile.
Selections reuse AST source anchors and revision verification.

Edges remain partial candidates. Relationships with endpoints absent from
the AST are omitted and counted in the view metadata. Runtime semantics
remain unverified. Synthetic tests and JavaScript syntax checks pass.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-54 bidirectional source synchronization.

## ATLAS95-54 — bidirectional source synchronization

Source lookup now includes detailed AST records and comments alongside
the active graph lens. Matches are ordered by source span size. Selecting
an AST-only result switches to Detailed AST and synchronizes the selection.
Double-clicking source also invokes lookup. Source highlighting retains
revision verification.

JavaScript syntax checks and focused tests pass. Browser/PAH acceptance
remains unverified.
Next: ATLAS95-55 node and relationship inspector.

## ATLAS95-55 — node and relationship inspector

The node inspector lists incoming and outgoing relationships for the
active graph lens. Selecting a relationship opens its evidence and
allows navigation to either endpoint with source synchronization.
Relationship navigation uses the current snapshot and view.

The list describes the active projection and inherits its analysis
limitations. Browser/PAH acceptance remains unverified.
Next: ATLAS95-56 cross-file visualization.

## ATLAS95-56 — cross-file visualization

Adds a focused group graph lens for retained cross-file candidate links and
reference nodes. Browse all reference outcomes by status, including unresolved
and ineligible references, and navigate to retained source endpoints. The
projection preserves original evidence and analysis revision. References
without graph nodes remain available in the outcome list.

Links remain unverified identity candidates. JavaScript projection checks
and syntax checks pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-57 search and filtering.

## ATLAS95-57 — search and filtering

Adds field queries for retained single-file and group graph record lists.
Search names, kinds, IDs, statuses, paths, parents and endpoints, with line
range overlap for single-file records. Cross-file outcomes also support search
and status filtering. Single-file lists are paginated and selection reveals
the corresponding page, clearing a filter when needed.

Search filters record lists; the shared graph remains unchanged. Results
retain the current analysis revision. JavaScript search and projection checks
and focused ATLAS95 tests pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-58 canonical artifact export.

## ATLAS95-58 — canonical artifact export

Adds canonical JSON export for the retained group snapshot alongside the
existing structured ZIP. Both formats use the same index audit and require
explicit authorization for historical or partial evidence. The JSON contains
the complete snapshot, its canonical digest and export-time verification
metadata. A local command verifies snapshot integrity without the repository.

Hashes do not authenticate the exporter or establish live source freshness.
Exports contain private source text. Canonical round-trip, tampering, stale
source and identity checks pass. Browser/PAH acceptance remains unverified.
Next: ATLAS95-59 standards-derived fixture suite.

## ATLAS95-59 — standards-derived fixture suite

Adds eleven original syntax fixtures with IEEE 716-1995 clause references,
selected AST counts, exact comment tokens and expected diagnostic codes.
The suite checks lexical and concrete-syntax round trips, graph parent
references and source spans, including CRLF commentary and malformed inputs.

The fixtures cover supported syntax subsets and recovery behavior. They
provide regression evidence and do not establish full IEEE conformance.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-60 comment and lexer regression suite.

## ATLAS95-60 — comment and lexer regression suite

Adds source-position and round-trip checks for multiline C/B commentary,
CRLF, literal recovery, digital numbers and deterministic malformed inputs.
The suite checks comment records and branch associations through the CST.

Fixes a crash on a bare B flag at end of input. Unterminated commentary now
reports its source span even when the flag has no following text.
The focused ATLAS95 suite passes. Browser/PAH acceptance remains unverified.
Next: ATLAS95-61 AST structural verification.

## ATLAS95-61 — AST structural verification

Adds a structural integrity report for the 1995 typed AST. It checks
identities, roots, parent references and cycles, source span bounds and
coordinates, and child containment. The single-file summary exposes the
report and the coverage evidence includes individual issues.

Verification describes tree integrity. Grammar conformance and semantics
remain unverified. Tests cover the authored fixture suite, corrupted trees
and a 6,000-node chain. Browser/PAH acceptance remains unverified.
Next: ATLAS95-62 semantic verification.

## ATLAS95-62 — semantic verification

Adds an integrity audit across the partial symbol, scope, type and expression
evidence. It checks source-linked identities, scope chains and cycles,
candidate references, type links and expression records. The report includes
unresolved reference and expression-family counts and appears in the
single-file summary and evidence view.

An internally consistent report does not verify visibility, type compatibility
or runtime behavior. Tests cover a parsed fixture and deliberately damaged
evidence. Browser/PAH acceptance remains unverified.
Next: ATLAS95-63 graph verification.

## ATLAS95-63 — graph verification

Adds integrity checks for control, data, signal, timing, call, resource and
databus graph projections. The report checks endpoints, AST anchors, candidate
links and definition names, and counts unresolved records. The single-file
summary and evidence view expose the report.

Graph integrity does not establish runtime execution or binding. Tests cover
nonempty projections and deliberately damaged graph evidence. Browser/PAH
acceptance remains unverified.
Next: ATLAS95-64 cross-file verification.

## ATLAS95-64 — cross-file verification

Adds an on-demand audit of retained group candidate links, local source
identities, graph endpoints and file-pair coverage. The group interface
verifies the snapshot and index before displaying the cross-file report.
Historical or partial evidence requires explicit selection.

The 1995 profile currently has cross-file resolution disabled. The report
shows resolution unavailable for that profile. Candidate consistency does
not establish visibility, type compatibility or runtime binding.
Tests cover candidate pairs, damaged evidence, unavailable resolution and
historical snapshots. Browser/PAH acceptance remains unverified.
Next: ATLAS95-65 revision compatibility.

## ATLAS95-65 — revision compatibility

Adds an on-demand compatibility report for retained provider contracts,
standard profile revisions, syntax and graph schemas, and view revision
alignment. The group interface reports declared compatibility separately
from source freshness. Historical or partial snapshots require opt-in.

The report performs no migration or reanalysis and cannot establish
behavioral equivalence. Tests cover Python, both IEEE profiles, generic
ATLAS, mismatched metadata and historical snapshots.
Browser/PAH acceptance remains unverified.
Next: ATLAS95-66 performance and scalability.

## ATLAS95-66 — performance and scalability

Optimizes CST source-span conversion and source-ordered field association.
Adds a synthetic benchmark for full analysis or CST construction and
regression checks for field association and source reconstruction.

A local 5,000-statement CST benchmark produced identical output hashes.
Median CST time was 1.43 s before and 1.21 s after over three measured runs.
Full-analysis timing at 1,000 statements showed no clear improvement.
These timings are environment dependent. Browser/PAH performance remains
unverified.

Run locally from the project root with
`PYTHONPATH=. python scripts/atlas95_benchmark.py --stage cst --statements 5000 --repeat 3 --digest`.
Next: ATLAS95-67 large-program verification.

## ATLAS95-67 — large-program verification

Adds a local synthetic program generator and verification command. It checks
CST round trips, complete multiword comment spans, expected calculation and
assignment counts, control and data edges, and AST, semantic and graph
integrity reports. Program size is user-selected without a fixed ceiling.

A local run with 3,000 calculations and 3,000 comments passed all checks
with 24,008 AST nodes. Analysis took approximately 2.35 s in this environment.
The workload is repetitive and does not establish general performance,
execution correctness or full IEEE conformance. Browser/PAH acceptance
remains unverified.

Run locally from the project root with
`PYTHONPATH=. python scripts/atlas95_verify_large.py --statements 3000`.
Add `--memory` to measure peak traced Python allocations.

Next: ATLAS95-68 standalone acceptance.

## ATLAS95-68 — standalone acceptance

Adds a local acceptance command using disposable original source files.
It exercises the standalone single-file view API, revision alignment,
multiword comments, Python syntax navigation, directory inventory, and
canonical export with stale-source rejection. The optional `--web` mode
also checks Flask routes through the in-process test client.

Run from the project root with
`PYTHONPATH=. python scripts/atlas95_standalone_acceptance.py`.
Add `--web` after installing the local web dependencies. The command emits
a JSON report and exits nonzero when a requested check fails.

Core acceptance passed locally. Flask was unavailable in the validation
environment, so web route acceptance remains unverified there. A Flask
test-client pass would still leave interactive browser acceptance pending.
No PAH integration or full IEEE conformance is established by this report.

Next: ATLAS95-69 PAH integration acceptance.

## ATLAS95-69 — PAH integration acceptance

Adds a local host-contract acceptance command. It checks fresh adapter
instances, explicit repository binding, host-owned detached launch policy,
strict process configuration and isolated subprocess configuration for two
temporary repositories. With Flask available it also checks the launch
specification and runs the standalone Flask route checks.

Run from the project root with
`PYTHONPATH=. python scripts/atlas95_pah_acceptance.py`.
Use `--require-web` to make missing Flask a failure. Without that flag,
missing web dependencies produce a partial report. Failed checks exit nonzero.

Local adapter and process configuration checks passed. Flask was unavailable,
so launch-spec and route checks remain pending in this environment. No live
PAH host, managed process supervision or interactive browser was verified.

Next: ATLAS95-70 documentation and coverage report.

## ATLAS95-70 — documentation and coverage report

Adds a reproducible inventory report with per-section counts and optional
rule-level JSON evidence from the original fixture suite. The current
inventory contains 426 rule headers and 12 exact-name observations across
11 fixtures. No production is marked conformance verified.

Updates the user manual with 1995 profile selection, source-linked views,
cross-file limitations and local acceptance commands. A regression test
keeps the published report aligned with the generated evidence.

The report measures exact-name observations in the supplied fixtures.
It cannot establish complete grammar coverage or execution semantics.
Live PAH and interactive browser acceptance remain unverified.

Next: ATLAS95-71 final acceptance and release.

## ATLAS95-71 — final acceptance and release checkpoint

Adds a local release-check command that runs the ATLAS95 unittest suite,
standalone acceptance, large-program verification, host-contract checks
and JavaScript checks when Node.js is available. The report preserves
partial host results and lists outstanding acceptance work.

Run from the repository root with
`PYTHONPATH=. python scripts/atlas95_release_check.py`.
Add `--require-web` to require Flask route acceptance. Failed local checks
exit nonzero. A successful local check leaves live acceptance pending.

This checkpoint prepares a partial-profile release candidate. It makes no
package version change, creates no Git tag and publishes nothing.
Live PAH instance acceptance, interactive browser acceptance and independent
IEEE conformance review remain open. The unittest command does not collect
pytest-only tests. Run the full project suite with the local dev dependencies
before release approval.

## ATLAS95-72 — local acceptance evidence

Adds a local review record command for the outstanding live PAH and browser
checks. Records are keyed by a fingerprint of tracked and nonignored
untracked working-tree files and stored in the Git directory. Earlier
records remain available when source contents change.

The command records human observations with notes and leaves all checks
pending initially. It does not verify the observations or the runtime
environment. See INSTALL.md for commands and scope.

Next: perform live acceptance on the intended machine and review the results.
