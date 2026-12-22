# Code Analyzer — Installation Guide

**PREPARED & AUTHORED BY BRYAN PORTILLO**
Code Analyzer / Installation Guide · External research-software edition · 4 December 2026

This guide covers **standalone core analysis**, the **standalone browser**, the optional **PAH-managed instance** path, and troubleshooting. Code Analyzer is distributed from the `Code_Repository_Cataloguer` repository and is installed independently of PAH.

## 1. Requirements

| Component | Requirement |
| --- | --- |
| Python runtime | Python **3.10 or newer** |
| Core | NumPy `>=1.24,<3.0` |
| Web interface | Flask `>=3.0,<4.0` and local `pah-shared>=0.4,<0.5` |
| Development tests | Optional `pytest>=8` |
| Source target | Existing local repository directory; Python for the main catalog, `.as`, `.atl`, or `.atlas` for the separate ATLAS view |
| PAH integration | Compatible installed PAH Core, optional; not required for the standalone app |

Core commands need no Flask installation. The web interface uses the **PAH_Shared table component** even when PAH itself is not running. That package is a Python dependency, not an obligation to run the host.

> **Local dependency note:** If `pah-shared` is maintained as a local wheel or standalone source checkout, install it from that source. Do not assume the intended build exists on a public package index. For fully offline installation, provide locally cached wheels for *all* dependencies, including Python build dependencies.

## 2. Set up an isolated environment

From the standalone `Code_Repository_Cataloguer` checkout:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip --version
```

The following commands use the Python environment activated above. Substitute the actual path to your locally accessible source repositories and wheel files.

### A. Install the core API and HTML report command

```bash
python -m pip install -e .
code-catalog-report --help
```

This installs the reusable `CodeAnalyzer` API, AST catalog functionality, similarity engine, and the HTML catalog CLI. Its package entry point is `code-catalog-report`.

### B. Install the standalone browser

If `pah-shared` is not installed yet, first install the compatible **local** wheel or source checkout:

```bash
python -m pip install /absolute/path/to/PAH_Shared
```

Then install the optional browser dependencies:

```bash
python -m pip install -e '.[web]'
python run.py --help
```

`requirements.txt` is an alternative installation path; it also includes Flask and `pah-shared` dependencies. Do not install both mechanisms unless your environment needs it.

### C. Optional test tooling

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
```

A web-only test may need the `[web]` extra as well. An absent optional local package can cause tests to be skipped or fail during collection; report the actual state rather than assuming a full integration pass.

## 3. Start the standalone interface

```bash
python run.py /absolute/path/to/python/repository
```

Open `http://127.0.0.1:5000` in a local browser. The launcher accepts optional arguments:

```bash
python run.py /absolute/path/to/repository --host 127.0.0.1 --port 5050
python run.py /absolute/path/to/repository --exclude .generated
python run.py /absolute/path/to/repository --no-gitignore
```

The default bind address is loopback (`127.0.0.1`), the default port is `5000`, and `.gitignore` exclusions are normally consulted. Use another port for a second independent standalone process.

`python app.py /absolute/path/to/repository` remains a compatibility launcher.

**Security:** The browser exposes repository information and supports a limited source-writing operation. Keep it on loopback. Do not bind it to an untrusted network interface.

### Windows PowerShell

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m pip install C:\path\to\PAH_Shared
python -m pip install -e '.[web]'
python run.py C:\path\to\python\repository
```

The browser and read-only analysis work are not guaranteed to have identical filesystem security features on every platform. The source-changing function-move path uses POSIX descriptor-safe operations in the current source, and may refuse such operations on Windows. Test your intended platform before relying on source changes.

## 4. Core API and report without Flask

```python
from code_analyzer import CodeAnalyzer

analyzer = CodeAnalyzer('/absolute/path/to/python/repository')
print(analyzer.status())
print(len(analyzer.catalog().nodes))
```

To generate a navigable HTML report:

```bash
code-catalog-report /absolute/path/to/python/repository -o catalog_report.html
```

Or run the compatibility command:

```bash
python codebase_catalog.py /absolute/path/to/python/repository -o catalog_report.html
```

The static report is a separate entry point from the interactive Flask interface.

## 5. Run through PAH (optional)

1. Install **PAH Core** using its root-level `INSTALL.md`.
2. Install **Code Analyzer** in the environment PAH uses for discovering module entry points, including the `[web]` dependencies.
3. Select a research workspace with an existing repository resource or a compatible project root.
4. In PAH's **Instances** interface, select Code Analyzer and request a **New Instance**, if supported by the installed host build.
5. PAH supplies a unique module-instance ID, runtime directory and local port. Code Analyzer receives an explicit repository binding and starts its own browser process.

The package advertises the `pah.runtimes` entry point `code_analyzer`. It uses the public launch adapter in `code_analyzer.integrations.pah` and the independent process entry point `code_analyzer.process_ui`. Do **not** launch `code_analyzer.process_ui` directly; it expects environment variables from the PAH supervisor.

An older PAH **Analysis** pane may expose a separate hosted view. An installed host's available controls determine whether you can use that route, the new instance interface, or both. PAH doesn't control Code Analyzer's internal repository cache or function-move implementation.

### Multiple instances

Two instances can inspect different repository roots in separate processes. Deliberately pointing them at the **same writable repository** also shares `.codebase_catalog/` state and the source tree, so simultaneous edits or cache regeneration require care. Instance identity is not a substitute for filesystem-level locking or separate Git working trees.

## 6. Generated output and local state

| Location | Purpose |
| --- | --- |
| `<analyzed-repo>/.codebase_catalog/` | Disposable source/similarity indexes, function-move backups, history, and transaction recovery data |
| Selected `--output` file | Navigable HTML catalog from `code-catalog-report` |
| Browser download | Exported map data (JSON/GraphML/DOT/CSV) or image (SVG/PNG); exact available option depends on view |
| PAH runtime directory | Instance-specific launcher/log state, supplied by PAH, not a replacement for analyzed source files |

Do not add generated analysis state to the Code Analyzer source repository or commit caches unintentionally in analyzed repositories. The shipped root `.gitignore` excludes common runtime outputs; an *analyzed* project may need its own ignore rules.

## 7. Troubleshooting

| Symptom | Check |
| --- | --- |
| `ModuleNotFoundError: flask` | Install the `[web]` extra in the interpreter used to launch `run.py` |
| `ModuleNotFoundError: pah_shared` or shared table asset error | Install a compatible local `pah-shared>=0.4,<0.5` package in the browser environment |
| Python catalog empty | Confirm the repository contains supported Python source and applicable ignore/exclude rules |
| ATLAS tab empty | Confirm selected root contains `.as`, `.atl`, or `.atlas` files; refresh the file list |
| ATLAS analysis rejected | Check selected path, symlinks, source changes during analysis, supported file sizes, and the reported diagnostics |
| Port `5000` busy | Choose another local port with `--port` or close the conflicting local application |
| Source change rejected | A stale preview, modified file, unsupported function type, or unsupported OS may prevent apply/undo; inspect the error and reload |
| PAH shows module unavailable | Verify the module, Flask, and `pah.runtimes` entry point are installed in PAH's active Python environment |
| Dependencies cannot install offline | Supply compatible local wheels and build requirements; do not silently switch to another interpreter or package version |

## 8. Updating and removing

Update an existing checkout deliberately, review its dependency constraints, and reinstall with `python -m pip install -e .` or `python -m pip install -e '.[web]'` as appropriate. Restart running standalone or PAH-managed processes to load the new code.

Remove the installed distribution from the **same environment** with:

```bash
python -m pip uninstall code-repository-cataloguer
```

Uninstalling the package does not remove source repositories, HTML reports, PAH's own runtime records, or `.codebase_catalog/` state under analyzed projects. Review those paths separately before deleting anything.

---

**Document authored by Bryan Portillo.** Code Analyzer is an independent analyzer with optional PAH supervision. The ATLAS parsing pathway uses a prior standalone ATLAS engine-derived snapshot and retains its own research lineage; source-level static evidence is not a claim of verified execution semantics.

## ATLAS95 release checks

From the repository root in the intended Python environment, run

```bash
PYTHONPATH=. python scripts/atlas95_release_check.py
PYTHONPATH=. python scripts/atlas95_release_check.py --require-web
```

The first command permits partial web acceptance. The second requires Flask
and checks the local web routes. Node.js is used for JavaScript checks when
available. Review the JSON report for pending checks.

Before release approval, run `python -m pytest -q` with the local development
dependencies, verify the interactive browser and a live PAH-managed instance,
and review the coverage report. The 1995 profile remains partial.

### Local acceptance review records

After applying the patches, initialize a record for the current checkout.

```bash
python scripts/atlas95_review_evidence.py init
python scripts/atlas95_review_evidence.py status
```

Perform the live checks in the intended environment. Record each observation
with a short note after checking it. For example, the following command
records a completed check only after you have performed it.

```bash
python scripts/atlas95_review_evidence.py record comment_boundaries passed --note "Checked the synthetic comment fixture in Detailed AST"
```

Available checks are `pah_instance`, `ast_navigation`, `comment_boundaries`,
`graph_lenses` and `browser_workflow`. Use `failed` for a failed observation
or `pending` to reopen a check. Avoid sensitive source text in notes.

Records are stored under the checkout's Git directory. The identity includes
tracked and nonignored untracked working-tree files. Ignored files and the
runtime environment are outside the fingerprint. Changes to the fingerprint
require a new record, while earlier records remain available in the Git
directory. Records contain human-reported observations and do not establish
independent IEEE conformance or automatically approve a release.
