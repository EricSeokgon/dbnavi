# DBNavi (working name)

**One Interface. Any Database. Any AI.**

[![Source version](https://img.shields.io/badge/source-v0.5.0--alpha.8-blue)](VERSION) [![Core Read specification](https://img.shields.io/badge/spec-0.1.0--draft-informational)](spec/README.md)

**Source version: `v0.5.0-alpha.8`** · **Specification: `0.1.0-draft`**

[Main version](https://github.com/EricSeokgon/dbnavi/blob/main/VERSION) · [Development version](https://github.com/EricSeokgon/dbnavi/blob/develop/VERSION) · [Changelog](CHANGELOG.md) · [Releases](https://github.com/EricSeokgon/dbnavi/releases) · [Tags](https://github.com/EricSeokgon/dbnavi/tags) · [Version policy](docs/VERSIONING.md)

Source version of this checkout — not necessarily a published release.

An open-source project aiming to define a vendor-neutral interface for AI agents to understand and safely operate databases. DBNavi is an experimental proposal, not an approved industry standard. This source includes restricted SQLite and Java 21/PostgreSQL reads, a Python/Tk desktop Studio, optional local-model planning and separate fixed synthetic change workflows. [한국어 문서](README.ko.md).

## What is in this source snapshot?

- Core Read contract `0.1.0-draft`: capability discovery, schema listing, table metadata and bounded parameterized queries.
- Machine-readable request/response envelope schemas, examples and conformance fixtures.
- SQLite adapter, JSON CLI, and an optional MCP SDK v2 bridge (official SDK stdio smoke tests passed; other hosts not verified).
- Java 21 Core Read API, JSON subprocess binding, restricted PostgreSQL compiler and disposable-database integration checks. [Java module](java-core/README.md).
- Optional metadata/glossary, canonical result values, structured relational reads, non-executing explain, local audit and diagnostics; discover capabilities before using source extensions.
- Tk Studio with local connection profiles, explorer/declared-FK ERD, SQL tabs, reviewed AI reads, performance views and local History. [Studio status and validation scope](docs/STUDIO_STATUS.ko.md).
- Separate policy-bound synthetic SQLite/PostgreSQL change planning, local review, one-row apply and receipt reconciliation. Ordinary Studio and Core Read/MCP stay read-only; general production writes are unsupported.

The [Studio status](docs/STUDIO_STATUS.ko.md) distinguishes baseline remote CI,
later local regressions and operator-provided Windows/model evidence. Recent
source changes are recorded under [Unreleased](CHANGELOG.md); their validation,
remote publication and release status are separate facts. Version and release
requirements are defined in the [version policy](docs/VERSIONING.md).

## Quick start (Python 3.11+, no runtime dependencies for CLI)

Clone the repository or extract an archive. Run from the repository root:

```sh
python -m dbnavi --version
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/capabilities.json
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/query.json
python -m unittest discover -s tests -v
```

The demo database contains synthetic data only. The init command refuses to overwrite an existing file. Example result rows: `[ ["Demo A", 20000], ["Demo B", 15000] ]`.

Install the optional test dependency to validate JSON envelopes: `python -m pip install -e '.[test]'` (on Windows PowerShell use `python -m pip install -e ".[test]"`).

## Actual local Ollama/Qwen evaluation

The [Windows evaluation guide](docs/LOCAL_MODEL_VALIDATION.ko.md) and
[RFC-0027](docs/rfcs/0027-local-model-evaluation.md) describe runtime preflight and
a reproducible Korean/English benchmark on an isolated synthetic SQLite fixture.
Record the installed model digest, quantization, advertised thinking controls and
observed GPU placement before assessing strict plans, expected results, latency
and returned token counts. Model downloads and runtime updates are separate steps.
The [Studio status](docs/STUDIO_STATUS.ko.md) summarizes reviewed operator evidence
for the fixed synthetic SQLite benchmark and a separate Studio read. Tooling CI
does not establish model accuracy. Broader workload quality, PostgreSQL real-model
results and independent runtime-policy checks remain tracked in
[issue #24](https://github.com/EricSeokgon/dbnavi/issues/24).

## Optional MCP bridge

In a virtual environment, install `python -m pip install -e ".[mcp]"`. The bridge uses the official Python MCP SDK v2 (`MCPServer`) and exposes four read-only tools via stdio. See `examples/mcp-config.example.json`; replace the executable and DB path with absolute local paths. Run the command `python -m dbnavi mcp-serve --db demo.sqlite --allow-table customers --allow-table orders` through a compatible host. No HTTP listener, no write tools, no model API key. The official Python MCP SDK 2.3.0 smoke tests passed in PR #11; third-party desktop host interoperability remains unverified.

## Specifications and governance

- [Draft specification](spec/README.md)
- [Project charter (Korean)](docs/CHARTER.ko.md)
- [RFC-0001: Core interface](docs/rfcs/0001-core-interface.md)
- [RFC-0002: Governed changes](docs/rfcs/0002-governed-write.md)
- [Roadmap](docs/ROADMAP.ko.md)
- [Test report](docs/TEST_REPORT.md)
- [Security](SECURITY.md)

## Safety and current limitations

Use trusted operator-owned synthetic or pre-sanitized sources. PostgreSQL setup
and managed profiles are restricted to the local demo connection policy. Local
AI planning requires a separately running loopback model and explicit consent to
send the question and selected metadata; query execution requires separate review.
Models and JDBC drivers are not bundled. The fixed synthetic change commands and
separate `studio-change` window require their own policy, review and apply steps.

User authentication, independent approver authentication, column masking, central
tamper-resistant audit, general/production writes and production workload guarantees
are not implemented. Automatic tab/session restoration and full/raw database export
are not provided. Explicit SQL-text files are implemented under Unreleased; they
do not separately serialize binds, limits, results or connection credentials.
The separate displayed-result CSV increment below has passed local and exact
feature-commit CI validation. Tk and a display are
required, and no standalone installer is
included. OS isolation and least privilege remain necessary. See [SECURITY.md](SECURITY.md)
and the [current status](docs/STUDIO_STATUS.ko.md). The name and distribution rights
must be verified before publishing; Apache-2.0 is the proposed initial license and
the license text is included.

The following version sections describe the increments that introduced each
feature; their version labels are not a list of published releases.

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

#### Unreleased: desktop start window and Windows portable preview

[RFC-0033](docs/rfcs/0033-studio-windows-portable.md) adds an explicit start window:
`python -m dbnavi.studio_launcher` or the installed `dbnavi-studio` GUI entry.
Choose an existing profile store or create a new one without overwriting a file;
opening the start window does not connect a source or initialize a guessed path.

The Windows x64 one-folder preview bundles Python/Tk/SQLite and opens the same
read workspace. Frozen scope is SQLite: saved JDBC profiles remain visible and
preserved, while source Studio retains existing SQLite/JDBC support. The package
has a separate disposable runtime check and actual frozen-executable CI, archive
hashes and provenance. Model servers stay separately configured.

The actual EXE and final archived ZIP passed the tested feature commit's workflows
in [PR #84](https://github.com/EricSeokgon/dbnavi/pull/84).
Implementation checks and Windows packaging evidence are recorded separately in
[Studio status](docs/STUDIO_STATUS.ko.md). See the [Windows guide](docs/STUDIO_WINDOWS.ko.md)
for startup, diagnostics and artifact scope. Native file-dialog/DPI manual checks,
installer/signing and frozen PostgreSQL support remain separate work.

### v0.5.0-alpha.3: filtered explorer and declared FK diagram
Search visible tables by name/schema and build a metadata-only ERD for 1–12 filtered tables. Inspect ordered declared FK pairs, including composite and self references; implicit target columns remain unnamed. Select an edge or drill into table details. No inferred cardinality, row reads or writes. See [RFC-0021](docs/rfcs/0021-studio-erd.md) and [Korean guide](docs/STUDIO_ERD.ko.md).

### v0.5.0-alpha.4: Studio SQL editor and result navigation
Open up to five query tabs with independent editor settings and last results. Highlight common lexical tokens, normalize keyword capitalization, choose explicit visible metadata completion, validate input bounds and sort/filter returned display rows. SQL policy remains with the read engine. Tab/session state stays in memory; explicit SQL files and the separate displayed-CSV increment are described below. AI uses a separate tab, and synthetic changes use a separate window. See [RFC-0022](docs/rfcs/0022-studio-sql-editor.md) and [Korean guide](docs/STUDIO_SQL.ko.md).

#### Unreleased: explicit SQL files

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
and trusted-local filesystem limits. This increment keeps the source and protocol
versions unchanged and adds no automatic session restore. Displayed-result CSV is
the separate RFC-0032 increment below.

#### Unreleased: export displayed CSV (implemented and feature-commit CI verified)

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
display-scale usability remains a separate check. The source and Core Read
versions remain unchanged.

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
