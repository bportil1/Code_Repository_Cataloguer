# Code Analyzer

**Repository structure, source relationships, similarity, and ATLAS inspection**

**PREPARED & AUTHORED BY BRYAN PORTILLO**
Code Analyzer software integration and documentation · External research-software edition · 4 December 2026

Code Analyzer (distributed from the **Code Repository Cataloguer** repository) is a local Python application for understanding source repositories. Its standalone browser brings together structural maps, definitions and dependencies, function-level similarity, duplicate candidates, and a limited, read-only ATLAS source inspection view. The analysis engine can also be used without the browser through the `code_analyzer.CodeAnalyzer` Python API.

The Python AST catalog and the ATLAS structural provider are **separate analysis pathways**. The ATLAS provider is based on a prior standalone ATLAS analysis project parser snapshot; its output is unverified structural evidence, not a validated implementation of hardware semantics or IEEE 716 compliance.

## At a glance

| Capability | What it provides |
| --- | --- |
| Repository Map | Interactive repository tree, symbol map, calls, imports, similarity, and duplication lenses |
| Symbol inspection | File, class, function, and method navigation with source and relationship context |
| Dependencies and definitions | Python import relationships, import-usage context, and searchable definitions |
| Similarity | Pairwise function comparisons, full or windowed matrices, nearest neighbors, and CSV export |
| Duplication and clustering | Candidate duplicate pairs, repository-level duplication metrics, K-means groups and PCA visualization |
| ATLAS | Read-only `.as`, `.atl`, and `.atlas` inventory and structural inspection, with diagnostics and source spans |
| Controlled source change | Preview/apply/undo for eligible top-level Python function moves, with change safeguards |
| Python API and report | Reusable `CodeAnalyzer` interface and an HTML catalog-report command |
| Optional PAH integration | Independently launched module processes and repository-context handoff when supported by the host |

## Quick start — standalone browser

Requires **Python 3.10+**, the appropriate Python dependencies, and a local repository to analyze. The browser requires Flask and a compatible local `pah-shared` installation (`>=0.4,<0.5`). Install that package from your trusted local PAH_Shared source or wheel.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[web]'
python run.py /absolute/path/to/python/repository
```

Open **http://127.0.0.1:5000**. If `pah-shared` is not already available to pip, install its local package first; see [INSTALL.md](INSTALL.md) for the installation variants, offline dependency guidance and Windows notes.

### Core Python API (without the browser)

```bash
python -m pip install -e .
```

```python
from code_analyzer import CodeAnalyzer

analyzer = CodeAnalyzer("/absolute/path/to/python/repository")
catalog = analyzer.catalog()
source_files = analyzer.lookup_source_files(limit=20)
```

For an independent HTML catalog report:

```bash
code-catalog-report /absolute/path/to/python/repository -o catalog_report.html
```

The legacy `python codebase_catalog.py ...` command remains supported.

## Working in the interface

1. Choose a local repository when starting Code Analyzer. Use **Open repository** or **Reanalyze** to change or refresh it later.
2. Start at **Repository Map** to explore the source tree. Choose Structure, Calls, Imports, Similarity or Duplication, and inspect a symbol in the right-hand panel.
3. Use **Dependencies** and **Definitions** to locate imports, symbol identities and source relationships.
4. Use **Similarity** for comparisons, complete-matrix export, duplicate candidates, and function clusters.
5. Use **ATLAS** for supported ATLAS source files. This is read-only and does **not** turn ATLAS files into Python similarity or refactoring inputs.

See [USER_MANUAL.md](USER_MANUAL.md) for workflow instructions, data interpretation, exported artifacts, safety constraints and troubleshooting. The partial 1995 profile and its verification boundaries are summarized in [ATLAS95_COVERAGE.md](ATLAS95_COVERAGE.md).

## Standalone application or PAH integration?

Code Analyzer is a standalone application: it owns its repository analysis, local caches, optional source changes and user interface. **Project Assistant Host (PAH)** is a separate orchestrator; it may supply a selected repository, launch independently supervised module processes and expose module status. It does not become the owner of Code Analyzer's parsing or similarity algorithms. Installation and availability of these integrations depend on the installed PAH environment. See [INSTALL.md](INSTALL.md).

## External communication boundary

Code Analyzer analyzes existing filesystem repositories; its call and dependency
networks are analytical graphs, not external network services. It does not clone
or fetch Git repositories, download models, provision dependencies, or execute
analyzed Python/ATLAS code. PAH owns managed acquisition and installation, and
those operations are governed by its canonical external communication policy.

The live browser uses same-origin API calls and installed local PAH_Shared assets.
A Content Security Policy restricts automatic external resource loads in both
standalone and PAH-hosted views, independent of the host permission. Exported
HTML reports carry an embedded resource policy with API connections disabled.
Missing shared assets must be supplied locally; there is no CDN fallback.
The core analysis API and CLI remain usable without PAH or PAH_Shared.

This is an application-level boundary, not an OS network sandbox: it does not
control user-initiated navigation, browser extensions, remote filesystem mounts,
modified reports, third-party code, or independent package-manager commands.
Any future owner-side network executor must consult the current PAH_Shared
runtime policy immediately before each external operation.

## Scope and interpretation

- Python relationship and similarity views are derived from static analysis. They are **not** proofs of runtime behavior or program equivalence.
- ATLAS results are structural **candidates** from an integrated prior standalone ATLAS analysis project parser snapshot. Semantic validation and similarity are **not** advertised ATLAS provider capabilities.
- Analyzed repositories may acquire disposable `.codebase_catalog/` indexes, similarity caches, and transaction/backup records. Do not treat them as source or push them into unrelated repositories.
- Safe function moves can modify source files; always review the preview and maintain a separate version-controlled backup.
- The core interface does **not** include a general-purpose IDE, debugger, terminal, or arbitrary source editor.

## Documentation

- [User Manual](USER_MANUAL.md) — interface and research workflows
- [Installation Guide](INSTALL.md) — standalone core, browser and PAH integration
- `MODULE.md` — existing programmatic integration boundary (retained pending the release-cleanup phase)

## Attribution and antecedents

**Documentation author: Bryan Portillo.** Code Analyzer's integrated application and research-software work are presented here with attribution to Bryan Portillo. Its ATLAS parser engine is a copied snapshot of the **prior standalone ATLAS analysis project** implementation and should not be represented as independently originated by this repository. The Python language AST facilities, dependencies and other referenced work retain their separate origins. These statements describe the documented implementation; they are not independent proof of historical contribution or ownership.

### Local ATLAS comment export

Run group analysis with the repository scope and ATLAS language to include all
discovered .as files. Download the complete ZIP from Structured analytical
export. The archive contains private source text. Keep it in a trusted local
directory.

The ZIP includes comments.jsonl and per-file comment_coverage in manifest.json.
Comments retain their source path, hash, offsets, line positions and termination
status. The exporter combines retained native comment records with unvalidated
flag-column lexical candidates, including unterminated candidates. This is not
a guarantee of full dialect coverage. Unavailable files are listed in coverage.
Older retained snapshots must be analyzed again to obtain the new candidates.
Historical or partial exports require explicit opt-in and a retained, verified
snapshot. A failed or missing index cannot be repaired by the opt-in.
