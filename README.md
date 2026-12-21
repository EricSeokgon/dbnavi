# DBNavi (working name)

**One Interface. Any Database. Any AI.**

[English](README.md) · [한국어](README.ko.md) · [Studio guide](docs/STUDIO.ko.md) · [Development status](docs/STUDIO_STATUS.ko.md) · [Roadmap](docs/ROADMAP.ko.md)

[![Source version](https://img.shields.io/badge/source-v0.5.0--alpha.9-blue)](VERSION) [![Core Read specification](https://img.shields.io/badge/spec-0.1.0--draft-informational)](spec/README.md)

**Source version: `v0.5.0-alpha.9`** · **Specification: `0.1.0-draft`**

**Windows download** · [v0.5.0-alpha.9](https://github.com/EricSeokgon/dbnavi/releases/tag/v0.5.0-alpha.9) was
[published](https://github.com/EricSeokgon/dbnavi/actions/runs/50284406717) on 2026-12-18. The unsigned prerelease provides the
portable ZIP, checksum and provenance. Earlier CI artifacts below are historical.

**Unreleased Studio demo** · On Windows, extract this source tree and run
`Start_Studio.cmd` with Python 3.11+ and Tk. Choose **Create demo profiles**,
then select a parent folder. Test and open **Demo A - Sales** and run
`sales.sql`. Disconnect and try **Demo B - Inventory** with `inventory.sql`.
The [demo](docs/STUDIO_DEMO.ko.md) is available in this development tree.
The published alpha.9 executable predates it.

[Main version](https://github.com/EricSeokgon/dbnavi/blob/main/VERSION) · [Development version](https://github.com/EricSeokgon/dbnavi/blob/develop/VERSION) · [Changelog](CHANGELOG.md) · [Releases](https://github.com/EricSeokgon/dbnavi/releases) · [Tags](https://github.com/EricSeokgon/dbnavi/tags) · [Version policy](docs/VERSIONING.md)

DBNavi is an experimental open-source interface for AI agents and operators to
inspect database metadata, plan bounded reads and review exact requests before
execution. It includes SQLite and Java 21/JDBC PostgreSQL adapters, CLI/MCP access,
a Python/Tk desktop Studio and a Windows x64 portable preview. The verified
portable build supports SQLite and local PostgreSQL through external Java/JDBC. Ordinary
Studio and Core Read/MCP remain read-only; synthetic changes use a separate,
policy-bound operator workflow. This project is an interface proposal rather than
an approved industry standard. The source version above is independent of published releases.

## Source candidate and recorded validation

[PR #93](https://github.com/EricSeokgon/dbnavi/pull/93) synchronized the product
source version to `0.5.0-alpha.9` (Python package `0.5.0a9`), with Core Read still
at `0.1.0-draft`. Its preparation commit
[`c01aeea849f7`](https://github.com/EricSeokgon/dbnavi/commit/c01aeea849f759dc32224a912538ce1a119e3a87)
passed both required main-push workflows:
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/49475214540)
and [Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/49475214522).
This is source-preparation evidence. It predates the release-asset promotion
workflow; any later main commit needs its own complete CI and sealed release
assets before publication. See [version and release policy](docs/VERSIONING.md).

### Included feature history

The earlier integrated implementation baseline before connection guidance was main
[`86ed45c43219ed54ee81abaebbd582d6ab6a4013`](https://github.com/EricSeokgon/dbnavi/commit/86ed45c43219ed54ee81abaebbd582d6ab6a4013).
It includes model/input/profile-audit integration in [PR #81](https://github.com/EricSeokgon/dbnavi/pull/81),
SQL files in [PR #82](https://github.com/EricSeokgon/dbnavi/pull/82), displayed CSV in
[PR #83](https://github.com/EricSeokgon/dbnavi/pull/83), the desktop launcher and
Windows portable build in [PR #84](https://github.com/EricSeokgon/dbnavi/pull/84),
and keyboard navigation/help with guarded profile file selection in
[PR #86](https://github.com/EricSeokgon/dbnavi/pull/86), and scaled layout in
[PR #87](https://github.com/EricSeokgon/dbnavi/pull/87), and external portable JDBC in
[PR #88](https://github.com/EricSeokgon/dbnavi/pull/88). Historical validation below
retains the exact source revisions to which each result belongs.

SQL files, CSV, portable distribution, keyboard navigation, scaled layout and
connection guidance are included in the `0.5.0-alpha.9` source candidate. Their
individual implementation and validation records are preserved in the
[changelog](CHANGELOG.md); a source version is separate from release publication.

The included connection-guidance increment, [RFC-0037](docs/rfcs/0037-studio-connection-guidance.md),
adds connection-field readiness, fixed setup guidance and guarded password/delete
dialogs. Save requires valid input syntax; Test/Open require unchanged saved
settings. Readiness updates do not resolve paths, inspect files, access a profile
store, launch Java or contact a source. Explicit operations retain the existing
canonical-path, revision, runtime, audit and read-policy checks. Local full
regression passed **633 tests: 618 passed, 15 environment skips, no failures**,
in **20.926 seconds**. Feature commit
[`f1ee4f8183b9349328fd9a7f853ecd0a64455a2a`](https://github.com/EricSeokgon/dbnavi/commit/f1ee4f8183b9349328fd9a7f853ecd0a64455a2a)
in [PR #91](https://github.com/EricSeokgon/dbnavi/pull/91) passed its
[Reference push](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803)
and [Reference PR](https://github.com/EricSeokgon/dbnavi/actions/runs/48772285509)
workflows, including actual Windows source/frozen checks and final ZIP execution.
Its [Java/PostgreSQL push](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570)
and [Java/PostgreSQL PR](https://github.com/EricSeokgon/dbnavi/actions/runs/48772285798)
gates also passed at that exact head. Later documentation/main revisions retain
their own verification gates.

The preceding [RFC-0036](docs/rfcs/0036-studio-portable-jdbc.md) increment in
[PR #88](https://github.com/EricSeokgon/dbnavi/pull/88),
adds an optional explicit Java executable to JDBC profiles, isolates external Java
from the frozen application's DLL/PATH settings, and enables loopback PostgreSQL
connections in the portable manager. It also adds a separate, explicitly selected
JDBC runtime diagnostic and a disposable Windows PostgreSQL build gate. Java,
the DBNavi wire JAR and the PostgreSQL driver remain external dependencies.

**Earlier RFC-0036 feature-commit validation complete:**
[`42ba4b021be3d2bcdd12b23d912d809733e81338`](https://github.com/EricSeokgon/dbnavi/commit/42ba4b021be3d2bcdd12b23d912d809733e81338)
passed [Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121)
and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833126),
including all 13 SQLite and 11 JDBC checks in the actual frozen EXE and final
extracted ZIP. The same feature head's pull-request workflows also passed.
The SQLite runtime check stays independent and does not launch Java or contact
a model. Existing source profiles without an explicit Java path retain their
Java-on-PATH behavior.

The download below now identifies the RFC-0037 feature build with connection
guidance. Earlier RFC-0036 artifacts retain their own source revision and checksum;
later documentation/main revisions require their own CI and artifact evidence.
[Detailed scope and earlier results](docs/STUDIO_STATUS.ko.md)

## What is in this source snapshot?

| Area | Implemented scope | Guide and limits |
|---|---|---|
| Core Read and adapters | Capability discovery, schema/table metadata, bounded parameterized reads, JSON schemas/fixtures; SQLite and Java 21/JDBC local PostgreSQL | [Specification](spec/README.md), [Java module](java-core/README.md). Restricted queries and allowlisted objects |
| Metadata and query extensions | Declared FK metadata, PostgreSQL canonical result values, business glossary, structured FK joins/aggregates, non-executing Explain, audit and diagnostics | [Extension specifications](spec/README.md). Explicit capability/opt-in and source-specific limits |
| Studio connections | Local profile create/edit/delete/test/open, workspace switching, optional Audit DB and Java executable; syntax readiness, fixed field hints and guarded confirmation dialogs | [Connections](docs/STUDIO_CONNECTIONS.ko.md), [RFC-0037](docs/rfcs/0037-studio-connection-guidance.md). No saved passwords; readiness does not probe files or establish connectivity. Exact feature Reference and Java/PostgreSQL gates passed |
| Explorer and ERD | Visible table filtering, column/PK/FK details, declared relation diagrams and drill-down | [ERD](docs/STUDIO_ERD.ko.md). No inferred relationships or schema editing |
| SQL workspace and files | Up to five tabs, formatting/completion, bind values, local result search/sort, Open SQL / Save SQL / Save SQL as | [SQL guide](docs/STUDIO_SQL.ko.md). UTF-8 SQL text only, 16 KiB; no automatic session restore |
| Keyboard and file selection | F6 focus movement, Ctrl+F6 workspace views, SQL-only Ctrl+PageUp/Down query tabs, F1 help; guarded profile Browse and fixed error guidance | [Windows guide](docs/STUDIO_WINDOWS.ko.md). Navigation does not dispatch reads or model requests |
| Scaled layout | Font-measured table rows, action-group reflow, wrapped guidance and local focus-revealing scroll areas in startup, profiles and ordinary workspace views | [RFC-0035](docs/rfcs/0035-studio-scaled-layout.md). Fresh-root synthetic Tk 100%/125%/150% checks passed; native Windows DPI and monitor transitions remain separate. ERD canvas card typography and the synthetic-change operator are excluded |
| Displayed CSV | Export the current tab's returned display cells in their filtered/sorted order | [SQL guide](docs/STUDIO_SQL.ko.md). Bounded display copy, up to 16 MiB; preserves display escaping/clipping |
| AI reads | Explicit question/metadata consent, proposal, exact request review, separate read action, model controls and one explicit correction | [AI guide](docs/STUDIO_AI.ko.md). Studio uses single-table SELECT/COUNT; model quality has a separate evaluation scope |
| Performance and History | Non-executing plans, FK templates, in-memory comparison, optional local audit statistics and metadata history | [Performance](docs/STUDIO_PERFORMANCE.ko.md), [History](docs/STUDIO_HISTORY.ko.md). No ANALYZE or automatic tuning; audit file scope is explicit |
| Windows portable | Start window, bundled Python/Tk/SQLite, isolated SQLite and explicit external-JDBC diagnostics, EXE/ZIP verification, manifests and licenses | [Windows guide](docs/STUDIO_WINDOWS.ko.md), [RFC-0036](docs/rfcs/0036-studio-portable-jdbc.md). Verified Windows x64 SQLite/local PostgreSQL preview; Java/JARs are external. Signing and installer remain planned |
| Governed synthetic changes | Separate candidate/preview/local review/single-row apply/receipt workflow for fixed SQLite/PostgreSQL sandboxes | [Change guide](docs/STUDIO_CHANGE.ko.md), [Recovery](docs/WRITE_RECOVERY.ko.md). No general production writes or independently authenticated approval |

Detailed implementation boundaries and historical evidence are recorded in
[Studio status](docs/STUDIO_STATUS.ko.md), [validation requirements](docs/STUDIO_VALIDATION.ko.md)
and the [changelog](CHANGELOG.md). Discover source capabilities before enabling extensions.

## Choose how to run

| Route | Requirements | Connection scope |
|---|---|---|
| Windows portable ZIP | Windows x64 desktop; Python/Tk are included; external Java 21+ and JARs for JDBC | SQLite and loopback PostgreSQL read workspaces |
| Studio from source | Python 3.11+, Tk and a desktop display | SQLite; existing local JDBC PostgreSQL settings with Java/JAR prerequisites |
| CLI | Python 3.11+; standard library for the SQLite CLI | Bounded SQLite/JDBC operations and explicit optional profiles |
| MCP stdio | Python plus the optional official MCP SDK v2 dependency | Read-only tools through a compatible host |

## Windows portable quick start

The following download is an **earlier RFC-0037 feature build**, retained with
its original evidence. For a published version, use the assets on
[GitHub Releases](https://github.com/EricSeokgon/dbnavi/releases). This historical
Actions artifact is not promoted as the `0.5.0-alpha.9` release ZIP.

[Download the historical verified RFC-0037 feature ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/artifacts/16517338935)
— **14,336,712 bytes**, built from feature commit `f1ee4f8183b9349328fd9a7f853ecd0a64455a2a`
in [PR #91](https://github.com/EricSeokgon/dbnavi/pull/91), including connection
readiness/dialog guards, external JDBC, scaled layout, keyboard navigation and
guarded profile file selection.
It contains **1,008 files**, including `DBNaviStudio.exe`, `_internal`, runtime
licenses, `manifest.json` and `verification.json`.

Both Reference and Java/PostgreSQL workflows passed for this feature revision,
including its same-head push and pull-request gates.

The CI build verified the actual frozen EXE and the final extracted ZIP against
SQLite and a disposable PostgreSQL 17 fixture. Its independent SQLite report
includes `tk_layout_100`, `tk_layout_125`, `tk_layout_150` and
`tk_keyboard_navigation`; its separate JDBC report contains all 11 required
connection/read/audit/history/lifecycle checks. All 12 final archive checks passed,
and the owned PostgreSQL fixture was stopped. Build scope is
`sqlite_jdbc_external_portable`. This is the exact PR feature build; later
documentation and main commits have separate artifacts. Earlier portable builds retain their own
provenance in [Studio status](docs/STUDIO_STATUS.ko.md).

1. Extract the entire ZIP into a new folder and keep `_internal` alongside the EXE.
2. Run `DBNaviStudio/DBNaviStudio.exe`.
3. Choose **Open profile store** for an existing Studio connection-settings file,
   or **Create profile store** to create a new file in an existing writable folder.
4. Select a saved profile, or choose **New**. For SQLite, enter its name, existing
   **SQLite file** and **Allowed tables**. For JDBC, configure the external
   prerequisites described below.
5. Use **Save profile → Test connection → Open workspace**. JDBC asks for the
   reader password separately at each Test/Open action.

A profile store holds connection settings; the SQLite source file holds the data.
Creating a profile store does not create a source database. **Audit DB (optional)**
is a third, separately initialized file; leave it empty when unused. The manager
supports both SQLite and JDBC profiles. The ZIP does not include Java, a DBNavi
wire JAR, a PostgreSQL driver or a PostgreSQL server.

The ZIP is an **unsigned portable preview** with no installer or automatic update.
Java/JARs, Ollama and models are separate prerequisites where applicable.
See the [Windows guide](docs/STUDIO_WINDOWS.ko.md) for startup options,
`--check-runtime REPORT.json`, troubleshooting and building from source.

ZIP SHA-256:

```text
7576ae6f78799dd144cf33c0836722d55a9f68178cb68d4e85b17cbe6f65373c
```

GitHub requires sign-in and repository read access for the artifact. This build
has a **14-day retention period**, expiring **2026-12-25 20:23:08 KST (11:23:08 UTC)**.
After expiry, select the artifact from a successful **main** run of
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/workflows/ci.yml)
or follow the build guide. Check that build's manifest/source SHA and checksum;
a later build will have its own digest.

### External PostgreSQL connections

The current portable manager accepts both SQLite and JDBC profiles. For JDBC,
select a loopback PostgreSQL URL, reader user, schema, allowed tables, the DBNavi
wire JAR and the PostgreSQL driver JAR. **Java executable (optional)** can select
an installed Java 21+ `java.exe`; leaving it blank uses external Java on PATH.
Save settings before **Test connection** or **Open workspace**. Each action asks
for the reader password again; the profile stores no password. Source Studio
retains the same profile format and existing Java-on-PATH behavior.

Use ASCII paths, with spaces permitted, for the **external Java installation and
both JARs** on Windows. Java 21's native launcher converts command-line arguments
through the Windows ANSI codepage, so characters outside that codepage can be
lost before classpath processing. The CI fixture uses separate ASCII dependency
paths while retaining Korean/spaced application, configuration, profile and audit
paths. Studio does not change Java binaries or the OS locale, and does not
generally reject non-ASCII profile paths. This increment does not claim arbitrary
Unicode Java/classpath support. See the
[documented launcher boundary](docs/rfcs/0036-studio-portable-jdbc.md#windows-postgresql-fixture-and-archive-gate).

The new diagnostic is an explicit operation:

```text
DBNaviStudio.exe --check-jdbc-runtime REPORT.json --jdbc-check-config CONFIG.json
```

It requires an operator-selected disposable fixture, a bounded non-secret config
with an explicit Java executable, and the reader password in the process variable
`DBNAVI_STUDIO_CHECK_PASSWORD`. It writes a new report and temporary local
profile/audit files, exercises managed Tk connection/read/history paths, and does
not contact a model. It does not provision a source database. Nine fixed
process/wire failure stages distinguish launch, classpath, response and source
failures without writing commands, paths, raw stderr or response data into the
report. See
[RFC-0036](docs/rfcs/0036-studio-portable-jdbc.md) and the
[Windows guide](docs/STUDIO_WINDOWS.ko.md) for the configuration and CI contract.
The existing `--check-runtime REPORT.json` continues to use only its synthetic
SQLite fixture and never launches Java. Both diagnostic paths passed in the
linked feature build and its final extracted archive.

## Quick start (Python 3.11+, standard-library SQLite CLI)

Clone the repository or extract a source archive. Run from the repository root:

```sh
python -m dbnavi --version
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/capabilities.json
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/query.json
```

The demo contains synthetic data only, and initialization refuses to overwrite
an existing file. Example query result: `[ ["Demo A", 20000], ["Demo B", 15000] ]`.
The SQLite CLI uses the standard library; JDBC and MCP have the separate
prerequisites described in their guides.

Start the new profile-store chooser with Tk available:

```sh
python -m dbnavi.studio_launcher
```

The installed `dbnavi-studio` GUI entry point opens the same chooser. Existing
direct-source and profile-store commands remain available:

```sh
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders
python -m dbnavi studio --profile-db studio-profiles.sqlite
```

The second command requires an existing initialized profile store. The chooser
can create one explicitly. See the [Studio guide](docs/STUDIO.ko.md),
[connection guide](docs/STUDIO_CONNECTIONS.ko.md) and [Java prerequisites](java-core/README.md).

## Validation and evidence scope

### Earlier feature validation: connection guidance (RFC-0037)

[RFC-0037](docs/rfcs/0037-studio-connection-guidance.md) adds pure input/size
validation, readiness-based Save/Test/Open controls, separate operation status,
fixed manager-specific errors and post-dialog context/revision checks. Tests
cover zero automatic filesystem/store/process/source/model activity, invalid and
unsaved drafts, cancellation, changed-and-restored fields, profile/scope/revision
changes during dialogs, privacy and existing profile compatibility.

Local full regression ran **633 tests: 618 passed, 15 environment skips, no
failures**, in **20.926 seconds**. The **34 new tests** comprise 14 pure input/error
checks and 20 manager checks, including poll registration before worker start and
failure cleanup. These counts are included in the full suite, not added to it.
Feature commit `f1ee4f8183b9349328fd9a7f853ecd0a64455a2a` in PR #91 passed all
four Reference and Java/PostgreSQL push/PR workflows at that exact head.

| Check | Feature result | Evidence |
|---|---|---|
| Reference push and PR | **Both passed at the exact feature head** | [Push](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803), [PR](https://github.com/EricSeokgon/dbnavi/actions/runs/48772285509) |
| Windows Studio source | **395 run: 393 passed, 2 platform-specific skips**, 39.631 seconds | [Windows job](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/job/149939200567). Skips cover POSIX executable mode and case-colliding file names |
| Java-enabled full Python suite | **633 run: 628 passed, 5 Windows-only skips, no failures**, 23.793 seconds | [Java/PostgreSQL push](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570); the exact-head [PR run](https://github.com/EricSeokgon/dbnavi/actions/runs/48772285798) also passed |
| Separate governed PostgreSQL apply | **9/9 passed**, 79.175 seconds | [Java job](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570/job/149939200051). Existing isolated synthetic-change checks, not ordinary Studio write authority |
| Actual frozen EXE and final extracted ZIP | **13 SQLite, 11 JDBC and 12 final archive checks passed** | [Reference build](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803), combined scope `sqlite_jdbc_external_portable`; owned PostgreSQL cluster stopped |
| Feature portable artifact | **14,336,712 bytes, 1,008 files** | [Artifact 16517338935](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/artifacts/16517338935). Build source/bytes/SHA-256 match uploaded artifact metadata |

The artifact's runtime is Python 3.12.10 x64, Tcl/Tk 8.6.15 and SQLite 3.49.1.
Existing diagnostic schemas/check names remain unchanged. Headless Tcl tests
exercise stale modal callback drift; actual Tk smoke covers form/button/status
behavior and ordinary prompts. Live JDBC/MCP and actual Tk SQLite/PostgreSQL
explorer, SQL/CSV, AI controls, connection readiness/managed audit, Performance,
History and isolated synthetic-change paths also passed. Native desktop
dialog/DPI QA and new real-model quality evidence remain separate. Overlapping
suites are not added together. Later documentation/main revisions require their
own gates and artifacts.

### Earlier external-JDBC increment (RFC-0036)

The CI results below belong to feature commit
`42ba4b021be3d2bcdd12b23d912d809733e81338` in PR #88. The Windows 2025 job
prepared a fresh loopback PostgreSQL 17 cluster, used external Java 21 and a
digest-pinned PostgreSQL JDBC 42.7.15 driver, and passed both SQLite and JDBC
diagnostics in the copied EXE and final extracted ZIP. Local regression is
separate evidence. Repeated runs and skipped checks are not added to pass counts.

The RFC-0036 local full regression ran **599 tests: 584 passed, 15 environment
skips, no failures**, in **22.236 seconds**. The **44 added checks** cover external
process isolation, JDBC diagnostics and their private-data-safe observer,
packaging, the Windows fixture, profile compatibility and launcher dispatch.
The skips include two new Windows-only checks; they are not counted as passes.
See the
[RFC verification record](docs/rfcs/0036-studio-portable-jdbc.md#verification-and-remaining-limits).

| Check | Result | Evidence |
|---|---|---|
| Local full Python regression | **599 run: 584 passed, 15 environment skips, no failures**, 22.236 seconds | [Development record](docs/STUDIO_STATUS.ko.md) |
| Python 3.11 / 3.12 / 3.13 | **All three jobs passed** | [Feature Reference CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121) |
| Windows Studio | **361 run: 359 passed, 2 platform-specific skips**, 33.953 seconds | Windows source job in the same Reference run; skips cover POSIX executable mode and case-colliding file names. Actual Tk launcher/keyboard/scaled-layout diagnostics also passed |
| Java-enabled full Python suite | **599 run: 594 passed, 5 Windows-only skips**, 23.333 seconds | [Feature Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833126) |
| Actual Tk source paths | **Passed** | Linux and Windows runtime diagnostics; SQLite/PostgreSQL SQL/CSV, connection/audit, AI, Performance, History and existing synthetic-change regression in the workflows above |
| Actual frozen Windows EXE and final ZIP | **13 SQLite checks, 11 JDBC checks and 12 packaging checks passed** | Copied EXE and final archive re-execution outside the checkout; Korean/spaced app/config/profile/audit paths, ASCII/spaced external Java/JAR paths, separate CWD, no Python on PATH and preserved inputs |
| Required layout and keyboard cases | **Passed in source and frozen diagnostics** | `tk_layout_100`, `tk_layout_125`, `tk_layout_150` and `tk_keyboard_navigation`; the portable verifier rejects reports missing a required case |
| Same-head pull-request gates | **Both passed** | [Reference PR run](https://github.com/EricSeokgon/dbnavi/actions/runs/48535846571), [Java/PostgreSQL PR run](https://github.com/EricSeokgon/dbnavi/actions/runs/48535846684) |
| Feature portable artifact | **14,325,960 bytes, 1,008 members** | [Artifact 16401445326](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121/artifacts/16401445326). Its distinct checksum remains in the [RFC-0036 record](docs/rfcs/0036-studio-portable-jdbc.md#verification-and-remaining-limits) |

Layout diagnostics create a fresh Tk root for each window at each scale and set
`96/72`, `120/72` or `144/72` pixels per point before creating fonts/widgets.
These simulate 100%, 125% and 150% of a 96-DPI reference. Requested synthetic
client sizes are bounded by Tk's reported maximum window size. The checks cover
focus reachability, requested button sizes, tree-row font fit and
state preservation while guarding source/model/probe/save/picker dispatch.
Product code only reads the existing Tk scale; the diagnostics do not establish
that Windows OS DPI settings or mixed-DPI monitor transitions were tested.

Historical RFC-0033 portable, RFC-0034 keyboard and RFC-0035 layout results, including their exact
commits and earlier artifact checksums, remain in [Studio status](docs/STUDIO_STATUS.ko.md).
The RFC-0036 evidence above does not establish verification of RFC-0037 or a later
documentation/main revision.

To run the Python regression from the repository root, include the optional JSON
envelope test dependency:

```sh
python -m pip install -e ".[test]"
python -m unittest discover -s tests -v
```

The feature artifact's frozen runtime reports Python 3.12.10, Tcl/Tk 8.6.15 and
SQLite 3.49.1, with a 64-bit architecture. Native file dialogs, OS DPI and monitor
transitions, physical keyboard/accessibility behavior on user machines and
broader real-model quality remain separate checks.

## Actual local Ollama/Qwen evaluation

The [Windows evaluation guide](docs/LOCAL_MODEL_VALIDATION.ko.md) and
[RFC-0027](docs/rfcs/0027-local-model-evaluation.md) describe preflight and a
Korean/English benchmark on an isolated synthetic SQLite fixture. Record the
installed model digest, quantization, reasoning controls and observed GPU placement
before assessing strict plans, results, latency and returned token counts.
Model downloads and server updates are separate steps.

Studio's model controls default to **20 seconds** and **Server default**. The
reviewed operator evaluation used explicit **180 seconds** and **`none`**;
these are evaluation settings, not changed defaults. Database timeout is separate.
Choose tables in the **AI query** list, consent to the current question/metadata,
generate a proposal, review the exact request, then use **Run reviewed read**.
See the [AI guide](docs/STUDIO_AI.ko.md) and [model-control RFC](docs/rfcs/0028-query-model-controls.md).

[Studio status](docs/STUDIO_STATUS.ko.md) distinguishes the fixed synthetic SQLite
benchmark, the operator's Studio read and tooling CI that uses fake HTTP/model
responses. CI success does not establish general model accuracy. Broader workloads,
PostgreSQL real-model results and independent runtime-policy checks remain tracked
in [issue #24](https://github.com/EricSeokgon/dbnavi/issues/24).

## Optional MCP bridge

In a virtual environment, install `python -m pip install -e ".[mcp]"`. The bridge
uses the official Python MCP SDK v2 (`MCPServer`) and exposes four core read-only
tools via stdio, with explicit optional extensions. Use
[the example configuration](examples/mcp-config.example.json), replacing the
executable and database path with absolute local paths. A compatible host can run:

```sh
python -m dbnavi mcp-serve --db demo.sqlite --allow-table customers --allow-table orders
```

The bridge has no HTTP listener, write tools or model API key. Official SDK stdio
checks are included in the integrated CI; the earlier SDK 2.3.0 checks are recorded
in [PR #11](https://github.com/EricSeokgon/dbnavi/pull/11). Other desktop-host
interoperability has a separate verification scope.

## Safety and current limitations

Use trusted operator-owned synthetic or pre-sanitized sources. PostgreSQL setup
and managed profiles follow the local demo connection policy. Local AI planning
requires a separately running model endpoint on a literal loopback address and explicit consent to send
the question and selected metadata; query execution requires separate exact review.
Models and JDBC drivers are not bundled. The fixed synthetic change commands and
separate `studio-change` window require their own policy, review and apply steps.

User authentication, independent approver authentication, column masking, central
tamper-resistant audit, general/production writes and production workload guarantees
are not implemented. Automatic tab/session restoration and full/raw database export
are not provided. SQL files save the SQL body, including user-written literals and
comments; they do not separately serialize binds, limits, results or credentials.
CSV saves bounded display cells with their formatting and clipping limitations.

Source Studio needs Tk and a display; the Windows preview bundles Tk. The current
portable build supports SQLite and external Java/JDBC on x64, with actual frozen
PostgreSQL verification scoped to the linked feature artifact and disposable
fixture. There is no installer, signing or automatic update. Java and both
JARs are neither bundled nor downloaded by the application. The Java launcher's
Windows codepage constraints still apply; prefer ASCII paths
for the external Java installation and both JARs. OS isolation and
least privilege remain necessary. See [SECURITY.md](SECURITY.md)
and [Studio status](docs/STUDIO_STATUS.ko.md). The project name and distribution
rights must be verified before publishing; Apache-2.0 is the proposed initial
license and the license text is included.

## Next development priorities

1. Validate native Windows 125%/150% DPI, mixed-monitor movement, file dialogs, physical keyboard focus and accessibility beyond the passed synthetic Tk scaling checks.
2. Exercise the new connection guidance and repeated open/disconnect/switch behavior with external Java installations on user machines; syntax readiness does not check runtime availability or credentials.
3. Validate the versioned prerelease flow, then develop signing, installer/uninstaller and update procedures.
4. Expand real-model evaluation to broader questions, repeats and PostgreSQL scenarios.

These remain planned work. Current scope and acceptance criteria are tracked in
[Studio status](docs/STUDIO_STATUS.ko.md), the [roadmap](docs/ROADMAP.ko.md) and
[validation requirements](docs/STUDIO_VALIDATION.ko.md).

## Specifications and governance

- [Draft specification](spec/README.md) and [RFC-0001: Core interface](docs/rfcs/0001-core-interface.md)
- [Project charter](docs/CHARTER.ko.md) and [RFC-0002: Governed changes](docs/rfcs/0002-governed-write.md)
- [Studio guides and current status](docs/STUDIO_STATUS.ko.md)
- [Historical test report](docs/TEST_REPORT.md), [changelog](CHANGELOG.md) and [version policy](docs/VERSIONING.md)
- [Contributing](CONTRIBUTING.md) and [security](SECURITY.md)

<details>
<summary>Feature notes and introduction history</summary>

The sections below preserve the commands, design notes and validation evidence
from each introduction increment. Their version labels are not a list of published
releases. Earlier limitations and test counts belong to those stages; use the
current implementation and validation tables above for the integrated baseline.

## v0.2.0-alpha.1 / publishing

The draft specification remains `0.1.0-draft`. This is not a full M1 release or a conformance claim. The Java API accepts maps and the new one-document JSON subprocess binding. The shared Python CLI and MCP bridge can select JDBC; live MCP and PostgreSQL checks passed on disposable CI fixtures in PR #11. See [M1 report](docs/M1_REPORT.ko.md), [initial issues](docs/INITIAL_ISSUES.md), and [publishing instructions (Korean)](docs/PUBLISH.ko.md).

## v0.3 development: optional metadata context
Enable the experimental profile with a stable operator-allocated source UUID. Example (synthetic DB):
```sh
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --source-key 47a0a450-5e83-4f93-961d-0754f72b7bad --request spec/extensions/metadata-context/request.example.json
```
The same flag enables an additional MCP tool. Without it, the Core Read contract and four MCP tools are unchanged. The profile provides scoped object IDs, native type declarations, conservative type hints and visible declared SQLite and PostgreSQL FK metadata. It does not sample rows, infer sensitivity or authorize writes. Cross-schema FK coverage remains outside this profile; separate canonical-value and business-glossary extensions are described below.
- [RFC-0004](docs/rfcs/0004-canonical-types.md)
- [RFC-0005](docs/rfcs/0005-semantic-metadata.md)

### v0.3.0-alpha.2 development increment
PostgreSQL FK metadata uses paired catalog key positions and returns only visible same-schema ordinary-table targets. Composite FK grouping is retained. An empty visible set is not proof of no relationships. New integration checks are in CI; see [RFC-0005](docs/rfcs/0005-semantic-metadata.md).

### v0.3.0-alpha.3: optional canonical result values
Enable the PostgreSQL projection-only value profile with `DBNAVI_CANONICAL_VALUES=1`.
Decimal precision and scale, local and UTC temporal values, opaque JSON text, and SQL NULL
versus JSON null are preserved in tagged cells. Default behavior stays unchanged;
SQLite type inference, typed input parameters, arrays and composite values are not supported.
See [RFC-0006](docs/rfcs/0006-canonical-values.md) and CI for the current test status.

### v0.3.0-alpha.4: optional business glossary
Use a trusted local operator glossary with the metadata context source UUID.
This synthetic example searches Korean and English aliases without reading rows:
```sh
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --source-key 47a0a450-5e83-4f93-961d-0754f72b7bad --glossary examples/glossary.sqlite.example.json --request spec/extensions/business-glossary/search.example.json
```
Use `metadata.business_context` for technical metadata plus curated definitions.
Both operations revalidate visible object/column identity; only operator-asserted approved mappings
are returned. This is deterministic keyword search, not embedding search or business-rule execution.
See [RFC-0007](docs/rfcs/0007-business-glossary.md). All metadata is untrusted data.

### v0.3.0-alpha.5: optional local AI query planner
A trusted running local OpenAI-compatible model is required (not bundled). Use only synthetic data.
The default is plan-only. The model sees the question and selected authorized metadata, not rows.
```sh
python -m dbnavi ask "List order amounts for customer 1" --db demo.sqlite --allow-table orders --table orders --model YOUR_LOCAL_MODEL --allow-metadata-to-model
```
Default endpoint: http://127.0.0.1:11434/v1/chat/completions. Override with --llm-url for another
literal loopback endpoint. Check server forwarding/retention separately. Add --execute for interactive
review and exact EXECUTE confirmation. Supports one table, explicit columns, COUNT(*), bound comparisons
and ordering in its default Core Read path. Optional structured relational reads and
an explicitly reviewed one-shot correction are described below. No automatic
execution or result narration is provided. See [RFC-0008](docs/rfcs/0008-query-agent.md).

For a local model validated with a longer response timeout, `ask` accepts
`--llm-timeout 180 --reasoning-effort none`. The model timeout is in seconds
(1–600; default 20); `--timeout-ms` independently limits the database read.
Omitting `--reasoning-effort` preserves the server default. Supply a reasoning
value only when the selected server/model supports it; `none` is an explicit
request, not omission. These controls also apply to an explicitly requested
correction. See [RFC-0028](docs/rfcs/0028-query-model-controls.md).

### v0.3.0-alpha.6: optional relational reads
Set DBNAVI_RELATIONAL_READ=1 to enable declared-FK INNER JOIN and grouped COUNT/SUM/AVG/MIN/MAX in a structured read plan. For the synthetic SQLite demo:
```sh
DBNAVI_RELATIONAL_READ=1 python -m dbnavi call --db demo.sqlite --allow-table orders --allow-table customers --request spec/extensions/relational-read/sqlite.example.json
```
The local AI planner may propose the same structured operation, still review-first. PostgreSQL uses its actual catalog FK ID, not the SQLite fixture ID. See [RFC-0009](docs/rfcs/0009-relational-read.md). Broader real-model quality, including PostgreSQL, remains tracked in [#24](https://github.com/EricSeokgon/dbnavi/issues/24); reviewed local SQLite evidence is scoped in the [Studio status](docs/STUDIO_STATUS.ko.md).

### v0.3.0-alpha.7: non-executing query explain
Enable the relational profile. Inspect the engine-native plan without running the underlying SELECT:
```sh
DBNAVI_RELATIONAL_READ=1 python -m dbnavi call --db demo.sqlite --allow-table orders --allow-table customers --request spec/extensions/query-explain/sqlite.example.json
```
The operation revalidates declared FKs and permissions, forbids arbitrary SQL and EXPLAIN ANALYZE, and bounds plan output independently. See [RFC-0010](docs/rfcs/0010-query-explain.md). Explain checks do not measure real-model quality; see the [evaluation scope](docs/STUDIO_STATUS.ko.md).

### v0.3.0-alpha.8: local query history and audit
Create a new separate, private audit file and opt in at the Python host:
```sh
python -m dbnavi init-audit --audit-db history.sqlite
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --audit-db history.sqlite --request spec/examples/query.json
python -m dbnavi history --audit-db history.sqlite --limit 20
```
The same --audit-db option is available to ask and mcp-serve. Query lifecycle, output counts and local review decisions are recorded, not SQL, parameters, questions or rows. A failed start blocks dispatch; a failed completion withholds the result. Local mutable history is not compliance-grade audit. See [RFC-0011](docs/rfcs/0011-local-audit.md).

### v0.3.0-alpha.9: local diagnostics and reviewed correction
```sh
python -m dbnavi diagnose QUERY_FAILED
python -m dbnavi analyze-plan --response explain-response.json
python -m dbnavi stats --audit-db history.sqlite --limit 100
```
The saved response must be a successful query.explain envelope. Plan hints are heuristic, not actual runtime or index DDL. Add --repair-on-failure to an existing interactive ask --execute command to offer one REPLAN after QUERY_FAILED, with fresh metadata and a second EXECUTE confirmation. No automatic retries or raw backend error/SQL/result transfer to the model. See [RFC-0012](docs/rfcs/0012-query-diagnostics.md). Broader real-model correction quality remains part of #24.

### v0.4.0-alpha.1: governed change planning (no mutations)
Generate a detached, policy-scoped typed UPDATE draft against synthetic metadata:
```sh
python -m dbnavi call --db demo.sqlite --allow-table customers --source-key 47a0a450-5e83-4f93-961d-0754f72b7bad --change-policy examples/change-policy.sqlite.example.json --request spec/extensions/governed-write-plan/sqlite.example.json
```
The draft includes complete PKs, caller-asserted old/new values, limited metadata and policy fingerprints, digest and expiry. No row state is verified; the draft is not persisted or approved. No actual writes, preview or apply. See [RFC-0013](docs/rfcs/0013-governed-write-plan.md).

### v0.4.0-alpha.3: verified before-values and local approval status
This combined preview/review increment registers plan digests in a dedicated operator-owned SQLite state file. Verify the actual PK row and expected old values using the read-only backend, then request local review and explicitly approve or reject in a terminal. No apply or write credential. Approval is not independent authenticated authorization; verification is not an atomic transaction snapshot. See [RFC-0014](docs/rfcs/0014-change-preview-review.md) and [PowerShell guide](docs/CHANGE_REVIEW.ko.md).

### v0.4.0-alpha.4: synthetic SQLite transactional apply
Explicitly initialize the synthetic write sandbox, register a plan with both policies and the version-2 local review store, preview and approve it, then use separate interactive apply-change with --enable-sandbox-write. The engine validates old values under BEGIN IMMEDIATE, commits one allowed UPDATE or rolls back, and consumes the plan before dispatch. No general database writes, remote apply or automatic retries. See [RFC-0015](docs/rfcs/0015-sqlite-sandbox-apply.md) and [PowerShell guide](docs/SQLITE_WRITE.ko.md).

### v0.4.0-alpha.5: synthetic PostgreSQL transactional apply
Separate local PostgreSQL 16 reader/writer roles, fixed sandbox schema, approved bound plan, final APPLY confirmation, table/row locking and exact before/after validation. Only one bigint amount UPDATE is supported; no generic write API or production use. See [RFC-0016](docs/rfcs/0016-postgres-sandbox-apply.md) and [PowerShell guide](docs/POSTGRES_WRITE.ko.md).

### v0.4.0-alpha.6: atomic synthetic transaction evidence and recovery
New v2 disposable SQLite/PostgreSQL fixtures commit a unique receipt with the UPDATE. Use reconcile-change for positive evidence only, and write-history for local history. Missing receipts remain unresolved; never retry ambiguous writes. No automatic migration, compensation or independent audit. See [RFC-0017](docs/rfcs/0017-write-recovery.md) and [guide](docs/WRITE_RECOVERY.ko.md).

### v0.4.0-alpha.7: AI-assisted synthetic change candidates
Use propose-change with both sandbox policies, explicit metadata consent and a separately running loopback model. The output is a validated but unregistered change.plan request. No row access during planning, approval or execution. Review and register the request separately, then follow the existing preview/review/apply workflow. See [RFC-0018](docs/rfcs/0018-ai-change-agent.md) and [PowerShell guide](docs/AI_WRITE.ko.md). Actual model accuracy remains deferred in #24.

### v0.5.0-alpha.1: DBNavi Studio desktop workspace
Run the optional Tkinter desktop client against a synthetic read-only source:
```sh
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders
```
The source explorer, metadata/FK details, SQL editor, JSON bind values and bounded result grid reuse Core Read. Later increments add managed profiles, reviewed AI queries and a separate synthetic change window, as described below. Saved credentials and a standalone installer are not provided. Tk and a display are required. See [RFC-0019](docs/rfcs/0019-studio-workspace.md) and [Korean guide](docs/STUDIO.ko.md).

### v0.5.0-alpha.2: Studio connection manager
```sh
python -m dbnavi init-studio-profiles --profile-db studio-profiles.sqlite
python -m dbnavi studio --profile-db studio-profiles.sqlite
```
Create, edit, delete and test local SQLite or loopback PostgreSQL profiles. Prompt for JDBC passwords per test/open; no saved passwords. Disconnect before switching to a fresh workspace. The direct-source CLI remains available. See [RFC-0020](docs/rfcs/0020-studio-connections.md) and [Korean guide](docs/STUDIO_CONNECTIONS.ko.md).

Managed profiles can select an optional **Audit DB** under
[RFC-0030](docs/rfcs/0030-studio-profile-audit.md). Initialize a separate file with
`python -m dbnavi init-audit --audit-db studio-audit.sqlite`, then select that file
in the profile and save. History and local audit statistics use the existing
metadata-only audit contract. Shared files include events from other sessions;
they are not filtered by profile or source. An omitted field preserves existing
profiles. A configured unavailable store blocks connection instead of falling
back to an unaudited session. Connection checks do not create audit events.

#### Included in v0.5.0-alpha.9: desktop start window and Windows portable preview

[RFC-0033](docs/rfcs/0033-studio-windows-portable.md) adds an explicit start window:
`python -m dbnavi.studio_launcher` or the installed `dbnavi-studio` GUI entry.
Choose an existing profile store or create a new one without overwriting a file;
opening the start window does not connect a source or initialize a guessed path.

The initial Windows x64 one-folder preview bundles Python/Tk/SQLite and opens the same
read workspace. RFC-0033 through RFC-0035 frozen scope is SQLite: saved JDBC profiles
remain visible and preserved in those builds. The package
has a separate disposable runtime check and actual frozen-executable CI, archive
hashes and provenance. Model servers stay separately configured.

[PR #84](https://github.com/EricSeokgon/dbnavi/pull/84) is integrated in main
`99c29f52e5b31e610ea6927568bb51eeef7e8cab`. That exact main commit passed
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48477312864)
and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48477312909),
including the actual EXE and final extracted ZIP. Historical main/feature evidence
remains in [Studio status](docs/STUDIO_STATUS.ko.md); the download above is the
separate RFC-0037 feature artifact with its own revision and checksum.
See the [Windows guide](docs/STUDIO_WINDOWS.ko.md)
for startup, diagnostics and artifact scope. Native file-dialog/DPI manual checks,
installer/signing remain separate work. The current source's external-JDBC
increment is specified below and has its own verification gate.

#### Included in v0.5.0-alpha.9: external Java/JDBC in the Windows portable app

[RFC-0036](docs/rfcs/0036-studio-portable-jdbc.md) adds the optional
`java_executable` profile field and a guarded file picker, preserves legacy
Java-on-PATH source profiles, and enables the portable manager's JDBC workflow.
Only the Java child's environment is sanitized. The Windows DLL search-directory
reset is limited to process creation and restored before waiting for the child;
the lock coordinates DBNavi's launch sites, not unrelated native loading in other
threads. Passwords remain in memory for each requested connection, and normal
read policy, optional local audit, AI consent and exact review stay in place.

The independent `--check-jdbc-runtime` command requires an explicit disposable
configuration and an environment-supplied reader password. The Windows build gate
uses a fresh loopback PostgreSQL cluster, external Java 21 and a pinned driver,
then repeats the actual frozen checks after ZIP extraction. Both Java and JARs
remain outside the deliverable. Feature commit `42ba4b021be3d2bcdd12b23d912d809733e81338`
passed the exact-head source and frozen workflows linked above; no new release
tag or real-model quality result is claimed.

#### Included in v0.5.0-alpha.9: connection readiness and guarded dialogs

[RFC-0037](docs/rfcs/0037-studio-connection-guidance.md) adds fixed guidance for
profile names, allowed tables, local JDBC URLs, reader/schema identifiers and
absolute file paths. The Save button requires valid syntax; Test/Open require
the saved settings to match the current form. Delete remains available for a
selected supported profile even when its unsaved draft is invalid. A separate
readiness line preserves the last operation result.

Password and delete confirmations retain their original profile, form revision
and scope, and reject stale dialog results before dispatch or deletion. Existing
saved-revision checks remain authoritative. Error messages use fixed allowlisted
codes without raw exceptions or an inferred authentication/Java diagnosis.
Typing does not inspect files or run a connection check; existing explicit
Save/Test/Open validation still applies. The feature preserved the profile format
and did not change the source/specification versions when first implemented.
The later `0.5.0-alpha.9` source preparation is recorded above. The Reference and
Java/PostgreSQL push/PR gates and the RFC-0037 ZIP linked above passed at the
exact feature revision. Later documentation/main commits require their own gates.

### v0.5.0-alpha.3: filtered explorer and declared FK diagram
Search visible tables by name/schema and build a metadata-only ERD for 1–12 filtered tables. Inspect ordered declared FK pairs, including composite and self references; implicit target columns remain unnamed. Select an edge or drill into table details. No inferred cardinality, row reads or writes. See [RFC-0021](docs/rfcs/0021-studio-erd.md) and [Korean guide](docs/STUDIO_ERD.ko.md).

### v0.5.0-alpha.4: Studio SQL editor and result navigation
Open up to five query tabs with independent editor settings and last results. Highlight common lexical tokens, normalize keyword capitalization, choose explicit visible metadata completion, validate input bounds and sort/filter returned display rows. SQL policy remains with the read engine. Tab/session state stays in memory; explicit SQL files and the separate displayed-CSV increment are described below. AI uses a separate tab, and synthetic changes use a separate window. See [RFC-0022](docs/rfcs/0022-studio-sql-editor.md) and [Korean guide](docs/STUDIO_SQL.ko.md).

#### Included in v0.5.0-alpha.9: explicit SQL files

[RFC-0031](docs/rfcs/0031-studio-sql-files.md) adds **Open SQL**, **Save SQL** and
**Save SQL as** for the current tab. Implementation, local regression and the
feature commit's CI validation are complete under [PR #82](https://github.com/EricSeokgon/dbnavi/pull/82).
Commit `8c2a642c5c6e23bc52d0af2dd471a76cba56f1cc` passed
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824207) and
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824283).
See [Studio status](docs/STUDIO_STATUS.ko.md) for the evidence and remaining manual
Windows scope. Files use UTF-8
with an optional input BOM, a case-insensitive `.sql` suffix and a 16 KiB limit.
Only SQL text, including its literal values and comments, is stored; it is not
automatically redacted. Open/save do not execute SQL or call a source/model/audit
service, and remain available while disconnected unless the workspace is busy.

Each tab tracks its file and unsaved text with `*`. Open and tab/window/disconnect
actions use Save/Discard/Cancel when SQL is unsaved. A successful Open resets binds,
query limits and prior results; it grants no execution permission. Save As requires
confirmation before replacing an existing file, while external changes block an
overwrite. Linked/nonregular files and configured source/audit/profile/glossary/JAR files
are rejected. See the [SQL guide](docs/STUDIO_SQL.ko.md) for the format, atomic-save
and trusted-local filesystem limits. This feature preserved the source/protocol
versions when first implemented and adds no automatic session restore. Displayed-result CSV is
the separate RFC-0032 increment below.

#### Included in v0.5.0-alpha.9: export displayed CSV (implemented and feature-commit CI verified)

[RFC-0032](docs/rfcs/0032-studio-csv-export.md) adds **Export displayed CSV** to
SQL workspace. It saves the current tab's already returned display cells in the
current search/sort order, including matching rows outside the scroll viewport.
It does not rerun a query, fetch additional rows, recover clipped values or call
a model/audit service. A retained valid result may be exported while disconnected;
busy, closed, invalid-filter and no-result states block export. Zero matching rows
may produce headers only. Complete grid/display/byte validation runs before the
first confirmation, separately from button readiness.

The format is UTF-8 BOM, comma-separated, all fields quoted, with CRLF records.
JSON string quotes, `null`, typed tags, escaped controls and clipped markers remain
display text. Formula-looking fields receive a leading apostrophe; exact ASCII
JSON negative numbers are exempt for data cells, but not headers. The confirmation
shows displayed/returned counts and display-format limits, plus truncation and
prefixed-field notices when applicable. This is a bounded display copy, not a
raw-value round-trip format or a guarantee about every spreadsheet application's
interpretation.

Use a `.csv` path, at most 16 MiB, and confirm an existing-target overwrite. Known
configured files and all open SQL file paths are protected; linked/nonregular
targets and external-change conflicts are rejected before an atomic replacement.
Export preserves SQL text, dirty/file state, binds, limits, results, filters and AI
consent. See the [SQL guide](docs/STUDIO_SQL.ko.md) and
[Studio status](docs/STUDIO_STATUS.ko.md) for the local-filesystem limits and
separate CSV validation status. The local full suite passed 425 of 438 tests with
13 existing environment skips; all 37 new CSV tests passed within the Studio
selection. [PR #83](https://github.com/EricSeokgon/dbnavi/pull/83) feature commit
`8f6e53f3271b90f810000734e5de4766cb7c6ba5` passed
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216299) and
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216224)
CI: Windows Studio 200/200; Java job 435/438 with 3 Windows PowerShell skips; actual
Tk CSV and SQL-file paths on both SQLite and PostgreSQL plus existing regression.
These links identify the tested feature commit. Native Windows file-dialog and
display-scale usability remains a separate check. This feature preceded the
`0.5.0-alpha.9` source bump; Core Read remains `0.1.0-draft`.

### v0.5.0-alpha.5: Studio local AI query assistant
Open the AI query tab on a configured read-only source, choose 1–4 visible tables and a local model, consent to each question/metadata transfer, then separately review and confirm the exact compiled read request. Single-table select/count, bounded results and one explicit QUERY_FAILED correction. No automatic execution, saved AI settings or result/model feedback. See [RFC-0023](docs/rfcs/0023-studio-ai-query.md) and [Korean guide](docs/STUDIO_AI.ko.md). Broader real-model validation remains tracked in #24; reviewed local evidence is scoped in the [Studio status](docs/STUDIO_STATUS.ko.md).

The AI query pane also exposes `Model timeout (s)` and `Reasoning effort` under
[RFC-0028](docs/rfcs/0028-query-model-controls.md). Defaults are 20 seconds and
`Server default`; choose 180 and `none` to reproduce those explicit evaluation
settings. `DB timeout (ms)` remains separate. Changing either model control
clears the proposal and consent, and correction preserves the reviewed settings.

Under [RFC-0029](docs/rfcs/0029-studio-ai-readiness.md), the pane shows local input
readiness near Generate and requires an actual selection in its AI table list.
Selecting a table in Source explorer is a separate action. Missing or invalid
local inputs keep Generate disabled and receive specific guidance before any
worker is scheduled; metadata consent and exact execution review still apply.

### v0.5.0-alpha.6: dedicated synthetic change operator GUI
The separate studio-change command uses the existing v2 SQLite/PostgreSQL synthetic write policies and review store. Manual or consented AI amount-only candidates, private exclusive draft, actual before-value preview, local approval/rejection, separate final APPLY (explicit opt-in) and receipt reconciliation. Ordinary Studio stays read-only. See [RFC-0024](docs/rfcs/0024-studio-governed-change.md) and [Korean guide](docs/STUDIO_CHANGE.ko.md). No independent authentication, production writes or real model validation.

### v0.5.0-alpha.7: Studio performance analyzer
Enable existing structured non-executing explain via DBNAVI_RELATIONAL_READ=1 in direct mode or studio --profile-db PATH --enable-query-explain for managed sessions. Native plan hierarchy, declared FK templates, heuristic diagnostics, pinned in-memory comparison and optional file-scoped audit statistics. No raw SQL EXPLAIN, ANALYZE, tuning DDL or measured speedup. See [RFC-0025](docs/rfcs/0025-studio-performance.md) and [Korean guide](docs/STUDIO_PERFORMANCE.ko.md).

## Studio history (v0.5.0-alpha.8)

The History tab reads bounded metadata from the explicitly configured local audit file, with local operation/status filters. The separate synthetic change window lists records for its session source binding and write policy. Selected receipt verification requires the exact original registered draft, preserves the active workspace and reuses the existing readonly source-receipt check/local reconciliation. Stored history is not live source evidence. See [the Korean guide](docs/STUDIO_HISTORY.ko.md) and [RFC-0026](docs/rfcs/0026-studio-history.md).

</details>
