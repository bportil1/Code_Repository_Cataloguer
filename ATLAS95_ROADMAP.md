# ATLAS95 — C/ATLAS parser reconstruction

Priority P0 (highest ecosystem development priority). Approved 2026-12-21.
Primary target IEEE Std 716-1995 (R2011); retain 1989 and separate generic modes.
The licensed reference stays outside the repository. No external services or
real user ATLAS files are required. Preserve Python and standalone operation.

All items pending except ATLAS95-00 (audit delivered; local acceptance pending).
Each sprint requires original fixtures, source spans, regression tests and an
explicit coverage status. No arbitrary processing ceilings or conformance claims.

| ID | Scope |
|---|---|
| ATLAS95-00 | Existing parser audit |
| ATLAS95-01 | Standards coverage inventory |
| ATLAS95-02 | Dialect architecture |
| ATLAS95-03 | Comment recognition |
| ATLAS95-04 | Statement lexer |
| ATLAS95-05 | Language component lexer |
| ATLAS95-06 | Formal grammar infrastructure |
| ATLAS95-07 | Concrete syntax tree |
| ATLAS95-08 | Typed AST architecture |
| ATLAS95-09 | Program and module structure |
| ATLAS95-10 | Preamble structure |
| ATLAS95-11 | Declarations and data types |
| ATLAS95-12 | Procedure definitions |
| ATLAS95-13 | Requirements and inclusion |
| ATLAS95-14 | Signal definitions |
| ATLAS95-15 | Events and timers |
| ATLAS95-16 | Digital configurations |
| ATLAS95-17 | Extensions and protocols |
| ATLAS95-18 | Complex signal definitions |
| ATLAS95-19 | Procedural structure |
| ATLAS95-20 | Expressions and calculations |
| ATLAS95-21 | Input/output |
| ATLAS95-22 | Conditional structures |
| ATLAS95-23 | Iterative structures |
| ATLAS95-24 | Control transfers |
| ATLAS95-25 | Single-action signal operations |
| ATLAS95-26 | Multiple-action signal operations |
| ATLAS95-27 | Digital operations |
| ATLAS95-28 | Timing and concurrency |
| ATLAS95-29 | Databus operations |
| ATLAS95-30 | Fields and subfields |
| ATLAS95-31 | Nouns and modifiers |
| ATLAS95-32 | Formal grammar reconciliation |
| ATLAS95-33 | Symbol table |
| ATLAS95-34 | Scope and lifetime |
| ATLAS95-35 | Type and dimension analysis |
| ATLAS95-36 | Semantic validation |
| ATLAS95-37 | Control-flow graph |
| ATLAS95-38 | Procedure call graph |
| ATLAS95-39 | Data-flow graph |
| ATLAS95-40 | Signal dependency graph |
| ATLAS95-41 | Resource relationship graph |
| ATLAS95-42 | Timing and event graph |
| ATLAS95-43 | Databus relationship graph |
| ATLAS95-44 | Cross-file resolution |
| ATLAS95-45 | Directory-level analysis |
| ATLAS95-46 | Unified program representation |
| ATLAS95-47 | Python/ATLAS analytical parity |
| ATLAS95-48 | Canonical graph integration |
| ATLAS95-49 | Hierarchical program overview |
| ATLAS95-50 | Detailed AST viewer |
| ATLAS95-51 | Comment visualization |
| ATLAS95-52 | Subtree extraction |
| ATLAS95-53 | Semantic graph lenses |
| ATLAS95-54 | Bidirectional source synchronization |
| ATLAS95-55 | Node and relationship inspector |
| ATLAS95-56 | Cross-file visualization |
| ATLAS95-57 | Search and filtering |
| ATLAS95-58 | Canonical artifact export |
| ATLAS95-59 | Standards-derived fixture suite |
| ATLAS95-60 | Comment and lexer regression suite |
| ATLAS95-61 | AST structural verification |
| ATLAS95-62 | Semantic verification |
| ATLAS95-63 | Graph verification |
| ATLAS95-64 | Cross-file verification |
| ATLAS95-65 | Revision compatibility |
| ATLAS95-66 | Performance and scalability |
| ATLAS95-67 | Large-program verification |
| ATLAS95-68 | Standalone acceptance |
| ATLAS95-69 | PAH integration acceptance |
| ATLAS95-70 | Documentation and coverage report |
| ATLAS95-71 | Final acceptance and release |

Earlier STD and UCA-GS work remains intact; reconcile overlapping pending work rather than delete it. Grammar dependencies and testing are incremental. The Universal Roadmap must be updated separately in its owning repository.
