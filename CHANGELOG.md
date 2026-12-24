# Changelog

Source snapshots are recorded here; published releases are listed separately on [GitHub Releases](https://github.com/EricSeokgon/dbnavi/releases).

## [0.5.0-alpha.13] - 2026-12-24

### Replace text in the active SQL query

Press **Ctrl+H** in the SQL editor. Use **F3** or **Shift+F3** to review
matches, then choose **Replace** for the highlighted match or **Replace all**
for the whole tab. **Undo** or **Ctrl+Z** in the editor reverses the last
edit, including a full **Replace all**, in one step.

- Matching includes comments and quoted strings. An empty replacement
  deletes the matched text. If the result would exceed 16 KiB in UTF-8,
  the entire edit is rejected.
- Replacing text leaves files, bind values and returned rows unchanged.
  Saving and running SQL remain separate actions. Core Read stays at
  `0.1.0-draft`. The Python package version is `0.5.0a13`.

[한국어 SQL 가이드](https://github.com/EricSeokgon/dbnavi/blob/v0.5.0-alpha.13/docs/STUDIO_SQL.ko.md) · [Replacement behavior](https://github.com/EricSeokgon/dbnavi/blob/v0.5.0-alpha.13/docs/rfcs/0041-studio-sql-replace.md)

## [0.5.0-alpha.12] - 2026-12-23

### Find text in a SQL query

Select a column name in the SQL editor and press **Ctrl+F**. Studio shows
the current match, total count, line and column in the active query. Use
**F3** or **Shift+F3** to move through matches, **Match case** to narrow
the search, and **Esc** to return to SQL.

- Find searches literal text, including strings and comments, without
  executing SQL or modifying the editor, bind values or result filter.
- Switching query tabs or opening another SQL file clears the search.
  The existing SQL file and profile formats and Core Read `0.1.0-draft`
  are unchanged. The Python package version is `0.5.0a12`.

[한국어 SQL 가이드](https://github.com/EricSeokgon/dbnavi/blob/v0.5.0-alpha.12/docs/STUDIO_SQL.ko.md) · [Search behavior](https://github.com/EricSeokgon/dbnavi/blob/v0.5.0-alpha.12/docs/rfcs/0040-studio-sql-find.md)

## [0.5.0-alpha.11] - 2026-12-23

### Keep or restore connection settings

Studio asks before discarding edits when you switch profiles, choose **New**
or **Reload**, or close the connection manager. **No** is the default.
It keeps your input and restores the previous selection after a cancelled switch.

Choose **Revert changes → Yes** to restore a saved SQLite or JDBC profile,
even when an incomplete field prevents saving. If another window changed or
deleted the saved profile, Studio keeps your edits. Restoring settings does
not save the form or connect to a database.

### Try it on Windows

- Extract the entire unsigned x64 portable ZIP and run `DBNaviStudio/DBNaviStudio.exe`.
- Choose **Create demo profiles** and select a local folder. Select **Demo A - Sales**,
  clear **Allowed tables**, then select **Demo B - Inventory**. Choose **No**
  to stay on Sales. Choose **Revert changes → Yes** to bring back the table list.
- The existing profile format and Core Read `0.1.0-draft` are unchanged.
  The Python package version is `0.5.0a11`.

[한국어 연결 가이드](https://github.com/EricSeokgon/dbnavi/blob/v0.5.0-alpha.11/docs/STUDIO_CONNECTIONS.ko.md) · [Implementation and tests](https://github.com/EricSeokgon/dbnavi/pull/98)

## [0.5.0-alpha.10] - 2026-12-21

### Try Studio with two SQLite profiles

Choose **Create demo profiles** on the start screen and select a local parent
folder. Studio creates a new subfolder containing two synthetic databases, a
profile store and two example queries. Existing stores stay unchanged.
Open **Demo A - Sales**, run `sales.sql`, then use **Disconnect / Profiles**
to try **Demo B - Inventory** with `inventory.sql`. Queries run only when
you request them. Reopen `profiles.sqlite` to use the same samples later.

### Windows and compatibility

- For the x64 portable build, extract the entire ZIP and run
  `DBNaviStudio/DBNaviStudio.exe`. The SQLite demo uses the bundled runtime.
- From a source checkout, use `Start_Studio.cmd` with Python 3.11+ and Tk.
  Add `--check` to exercise profile switching, SQL results and layout checks.
- The existing profile format and Core Read `0.1.0-draft` remain unchanged.
  The Python package version is `0.5.0a10`.

[한국어 샘플 가이드](https://github.com/EricSeokgon/dbnavi/blob/v0.5.0-alpha.10/docs/STUDIO_DEMO.ko.md) · [Implementation and tests](https://github.com/EricSeokgon/dbnavi/pull/96)

## [0.5.0-alpha.9] - 2026-12-16

### Studio and Windows portable

- Synchronize the product source version to `0.5.0-alpha.9` and Python package
  version to `0.5.0a9`. Core Read remains `0.1.0-draft`; this source entry does not
  establish that a GitHub Release has been published.
- Include explicit SQL file open/save, bounded displayed-result CSV, keyboard
  navigation, scaled layout and connection-field guidance with saved-profile
  and post-dialog checks. Existing read policy and exact AI review remain in place.
- Support SQLite and loopback PostgreSQL in the Windows x64 portable app through
  external Java/JDBC, with separate SQLite and JDBC runtime diagnostics.

### Verified prerelease assets

- Promote the unchanged ZIP tested by successful exact-main CI, with its original
  `.zip.sha256` checksum and `.provenance.json` evidence. Release publication does
  not rebuild or repackage it.
- Validate source/version, latest required CI runs and attempts, artifact identity,
  digests, ZIP inventory and final SQLite/JDBC reports before staging a draft.
  Verify uploaded assets, recheck main/CI, create an absent tag, then publish an
  experimental prerelease. Existing tags and conflicting assets are never replaced.
- Preserve an explicit draft-resume path before tag creation. A partial or
  uncertain outcome after tag creation requires inspection rather than an
  automatic retry. See [version and release policy](https://github.com/EricSeokgon/dbnavi/blob/v0.5.0-alpha.9/docs/VERSIONING.md).

### Scope

- The portable ZIP is unsigned. Java 21, JDBC JARs, databases, credentials, Ollama
  and model weights are separate prerequisites. An installer and automatic update
  are not included.
- Native Windows DPI/multi-monitor behavior, screen-reader accessibility and
  broader real-model/PostgreSQL accuracy remain separate validation work.

## Development history included in 0.5.0-alpha.9

The records below preserve individual implementation stages before the alpha.9
source-version preparation. Test counts, artifact links and original scope or
version statements belong to the exact revisions named in each record. They are
historical evidence, not results for a later commit or the published release ZIP.

### Studio connection readiness and guidance (RFC-0037)

- Share pure profile syntax validation with authoritative canonical validation.
  Show fixed field guidance while editing without filesystem, runtime, source,
  profile-store or model calls. Preserve optional Java/audit omission and existing
  profile shape, identifier/URL policy and canonical path validation.
- Enable Save only for valid draft syntax and Test/Open only for unchanged saved
  settings. Keep Delete independent from draft validity and show readiness
  separately from completed or failed operation results.
- Use fixed connection-manager error guidance instead of SQL-editor guidance.
  Do not expose raw exception text or claim a specific Java/authentication cause.
- Recheck password/delete dialog context and saved revision before dispatch;
  reject changed/restored drafts and nested prompts. Register completion polling
  before starting a connection worker and cancel it if worker startup fails.
- Extend headless behavior tests and actual SQLite/JDBC source/frozen smoke
  assertions without changing diagnostic report check names.
- Local full regression: 633 tests, 618 passed, 15 environment skips, no failures,
  20.926 seconds. The 34 additions (14 input and 20 manager behavior tests) are
  included in this total.
- Feature commit `f1ee4f8183b9349328fd9a7f853ecd0a64455a2a` passed
  [Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803) and
  [Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570),
  plus both same-head PR workflows. Windows Studio: 395 run, 393 passed, 2 skips
  (39.631 s). Java-enabled full suite: 633 run, 628 passed, 5 Windows-only skips
  (23.793 s). Actual source Tk, frozen SQLite/JDBC and final ZIP passed. README
  pins that feature artifact's source, size, checksum and expiration; later
  documentation/main revisions require their own verification.

### Studio Windows portable external JDBC (RFC-0036)

- Add optional `java_executable` to JDBC profiles, its Browse control and protected
  file set. Preserve legacy omission, per-session password prompts, explicit
  reader environment isolation, revision checks and local audit separation.
- Enable JDBC in the frozen desktop entry. Launch native external Java with a
  child-only environment, sanitized bundle PATH and resolved executable. Reset
  the Windows bundle DLL directory only while creating the child, then restore
  it before waiting. Reap failures/timeouts and keep fixed public error messages.
- Add separate `--check-jdbc-runtime REPORT --jdbc-check-config CONFIG` diagnostics
  for an explicit disposable loopback fixture. Keep the existing SQLite diagnostic
  independent and free of Java/model dispatch. Passwords remain environment-only
  for diagnostics and are absent from configuration, reports and arguments.
- Require actual frozen managed Save/Test/Open, metadata, bounded parameterized
  read, scope denial, private local audit/history/statistics and clean close on
  both the initial bundle and final extracted ZIP. Verify reports, configuration,
  external executable/JAR hashes and unchanged parent runtime state.
- Classify diagnostic Java startup, classpath and wire failures with fixed values,
  preserving actual calls and excluding private output. Actual Windows runs found
  native Java 21 code-page limitations for its installation and classpath paths.
  Use ASCII/spaced external Java/JAR fixtures while retaining Unicode/spaced
  application, config, profile, audit and SQL/CSV paths. Do not change OS locale
  or claim a UTF-8 flag fixes the native launcher.
- Run portable CI on Windows 2025 with a fresh owned PostgreSQL cluster, external
  Java 21 and digest-pinned pgJDBC 42.7.15. Stop the owned server in cleanup and
  upload only after the integrated scope passes. No Java, JAR, database, password
  or model is bundled.
- Feature commit `42ba4b021be3d2bcdd12b23d912d809733e81338` passed both
  [Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121) and
  [Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833126)
  workflows, plus both exact-head PR workflows. Windows Studio: 361 run, 359
  passed, 2 skips (33.953 s). Java-enabled full suite: 599 run, 594 passed,
  5 Windows-only skips (23.333 s). Actual frozen SQLite/JDBC and final ZIP passed;
  the README records that feature artifact's exact source, size, checksum and
  expiration. Later documentation/main commits require their own CI gates.
- Local full regression: 599 run, 584 passed, 15 environment skips, no failures
  (22.236 seconds). The new 44 tests are included, not added to that total.

### Studio scaled layout and reachable controls (RFC-0035)

- Measure the configured font for the namespaced `Studio.Treeview` style and
  size ordinary Studio rows from its linespace and padding. Bound initial and
  minimum windows by the existing Tk scale and reported screen dimensions.
- Reflow action groups with `FlowRow`, wrap stretched explanatory labels, and
  add local `ScrollArea` containers to startup, the profile form and ordinary
  workspace views. Focus reveals controls in both axes; existing editor/grid
  scrolling remains local and no global wheel binding is added.
- Preserve fields, query tabs, SQL/bindings/limits/results, filters, file/dirty
  state and AI consent/exact review during resize and focus changes. Keep
  RFC-0034 navigation and explicit SQL-file/CSV/model/read actions unchanged.
- Add headless layout/scroll coverage and required source/frozen runtime checks
  `tk_layout_100`, `tk_layout_125` and `tk_layout_150`. Each uses fresh Tk roots
  with scaling set before fonts/widgets at 96/120/144 DPI against constrained
  synthetic client sizes, and rejects source/model/probe/save/picker dispatch
  during layout. The portable verifier rejects reports missing any case.
- Actual Linux/Windows Tk and frozen/final-ZIP diagnostics passed for feature
  commit `be25e983fad5fa5a10df33a878b5b0f814734a7e`, alongside
  [Reference CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033083)
  and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033293).
  Windows Studio ran 317 tests (316 passed, 1 skip); the Java-enabled suite ran
  555 (552 passed, 3 Windows-only skips). The feature ZIP has its own source/hash
  in the README and status record. Later commits/builds require their own gates.
- Synthetic Tk scaling does not validate native Windows DPI or mixed-monitor
  transitions. ERD canvas card typography and the separate synthetic-change
  operator are outside this increment. Diagnostic sizes respect the window
  manager's maximum without relaxing control-containment assertions.
- Local full regression ran 555 tests: 542 passed, 13 existing environment
  checks skipped, no failures (22.028 seconds). Targeted runs overlap this count
  and are not added to the actual Tk/Windows/frozen results.

### Studio keyboard navigation and profile pickers (RFC-0034)

- Add per-workspace F6 focus movement, Ctrl+F6 view navigation, SQL-only
  Ctrl+PageUp/PageDown query-tab navigation, and visible F1 keyboard help.
  Preserve ordinary Tab editing and the existing explicit read/model actions.
- Preserve each query tab's SQL, bindings, limits, local result and dirty state
  through the existing editor switch; block view/tab shortcuts while busy or closed.
- Give startup/connection/workspace windows explicit initial focus and make
  read-only review text reachable for keyboard inspection.
- Guard profile Browse before and after modal selection and path resolution;
  preserve canceled/stale forms and show fixed guidance for picker errors.
- Add actual Tk event-based navigation to the source and frozen runtime diagnostic,
  and require its named check when verifying a Windows bundle. Native picker
  appearance, monitor scaling and screen-reader checks remain separate evidence.

### Local model evaluation and query controls

- Add RFC-0027, bounded local Ollama preflight and a Windows hardware/runtime wrapper.
- Add fixed bilingual synthetic SQLite evaluation with separate semantic/result correctness, clarification, containment, latency and token evidence.
- Keep default request settings unchanged while exposing explicit evaluation timeout/token/reasoning controls and sanitized per-call metrics.
- Record runtime-declared thinking controls; distinguish OpenAI `none` from model-defined `off` instead of assuming accepted options were honored.
- Clarify ascending/descending instructions, including Korean sort direction, without changing the synthetic fixture's expected results.
- Add repeatable evaluation `--case-id` selection, rejecting duplicate/unknown IDs and conflicting `--case-limit` use before source/model or output work.
- Add RFC-0028 model timeout and optional reasoning effort to CLI `ask` and Studio AI queries. Preserve the 20-second/default-omission behavior, separate database timeouts, and frozen settings during an explicitly requested correction.
- Keep model/tooling correctness and actual model-quality evidence separate; the reviewed synthetic SQLite results and remaining PostgreSQL/policy scope are summarized in [Studio status](docs/STUDIO_STATUS.ko.md).

### Studio readiness and managed audit

- Add RFC-0029 local input readiness: require an actual AI-list table selection, valid fields and fresh consent before generation; show fixed field guidance without replacing completed read status.
- Add RFC-0030 optional initialized audit-file paths to SQLite/JDBC profiles. Preserve legacy field omission and revision checks, reject source/profile/JAR file aliases, and validate the configured audit store before source work without writing probe events.
- Reuse metadata-only local History/statistics with file-wide scope; do not save SQL, parameters, questions or result rows in the audit store.
- Extend the optional PostgreSQL connection smoke coverage to managed audit, History/statistics and session isolation. The P0 baseline's actual execution evidence is linked below, separately from the new SQL-file increment.
- Normalize the profile-audit test fixture's temporary root so Windows 8.3 paths compare against the application's resolved paths; retain strict path, alias and hardlink assertions.
- Align the README and specification overview with implemented Tk, local AI and fixed synthetic change paths while retaining their restricted scope and existing wire contract.

### Studio SQL files (RFC-0031, implemented and feature-commit CI verified)

- Specify explicit Open SQL / Save SQL / Save SQL as for the current tab, per-tab file/dirty state, and SQL-editor-only shortcuts. Persist SQL text as entered, including literals/comments, without separately serializing binds, limits, results, model proposals or connection credentials.
- Accept bounded UTF-8 `.sql` files, including an optional input BOM; validate the candidate before unsaved-text decisions and recheck it before replacing the current tab. Successful Open resets binds, query limits and prior results.
- Require Save/Discard/Cancel for unsaved SQL before replacing/closing tabs, disconnecting or closing the workspace. Preserve tabs on cancellation or save failure, including multi-tab close flows.
- Specify explicit existing-target overwrite confirmation, external-change conflicts, protected source/audit/profile/glossary/JAR paths, link/nonregular-file rejection and same-directory atomic saves.
- Keep file actions independent of DB connections and source/model/audit execution. Add filesystem/state and headless callback tests plus actual Tk SQLite/PostgreSQL smoke coverage.
- Local regression: 401 tests, 388 passed and 13 existing platform/runtime skips; Studio selection 163 passed, including the separate 33/33 file/UI selection. Compile and whitespace checks passed. Actual Tk/live PostgreSQL were not run in this development environment.
- [PR #82](https://github.com/EricSeokgon/dbnavi/pull/82) feature commit `8c2a642c5c6e23bc52d0af2dd471a76cba56f1cc` passed [Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824207) and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824283): Windows Studio 163/163, Java job 398/401 with 3 Windows-only skips, and actual Tk SQL-file SQLite/PostgreSQL plus existing connection/audit/performance/history/synthetic-write regression. Do not add overlapping selections or push/PR reruns together. Later documentation-only revisions are rechecked separately; these links identify the tested feature commit.

### Studio displayed-result CSV (RFC-0032, implemented and feature-commit CI verified)

- Add explicit Export displayed CSV for the current SQL tab's existing display cells in current search/sort order. Include matching returned rows outside the scroll viewport; do not refetch rows, rerun SQL, recover clipped raw values or dispatch model/audit operations.
- Specify UTF-8 BOM, comma separators, all-field CSV quoting and CRLF records. Preserve JSON display quotes, null/typed tags, escaped controls and clipped markers; prefix formula-looking headers/cells with an apostrophe, with a narrow exact-negative-number exception for data cells.
- Confirm displayed/returned counts and display-text limits before choosing a destination. Show truncation and prefixed-field counts when applicable. Permit header-only output for a valid zero-match view and retained-result export while disconnected.
- Bound output and existing-target snapshots to 16 MiB; protect configured source/audit/profile/glossary/JAR files and every open SQL file path. Require explicit existing-target overwrite, reject changed/link/nonregular destinations, and use same-directory atomic replacement.
- Preserve SQL dirty/file state, binds, limits, results, filters and AI consent. Recheck tab/view/busy/closed state after dialogs before file I/O.
- Add serializer/filesystem, headless UI and actual Tk SQLite/PostgreSQL coverage. Local regression ran 438 tests: 425 passed and 13 existing environment checks were skipped. Studio selection passed 200 tests, including all 24 new CSV helper and 13 UI tests; these counts overlap. Compile and whitespace checks passed.
- [PR #83](https://github.com/EricSeokgon/dbnavi/pull/83) feature commit `8f6e53f3271b90f810000734e5de4766cb7c6ba5` passed [Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216299) and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216224). Windows Studio passed 200/200; the Java job passed 435/438 with 3 Windows PowerShell skips. Actual Tk CSV/SQL files passed with both SQLite and PostgreSQL, alongside existing managed audit, performance, history and governed-change paths. The feature commit's PR workflows also passed; keep overlapping executions separate.
- These links record the exact tested feature commit, independently of prior RFC-0031 evidence and later documentation revisions. Native Windows file-dialog/display-scale usability and the source-update package have separate verification scopes. Source and Core Read versions remain unchanged.

### Studio desktop launcher and Windows portable preview (RFC-0033)

- Add a separate GUI entry and start window for explicitly opening or exclusively creating a local profile store. Preserve existing source/model consent and connection actions; do not initialize a guessed default path.
- Bound frozen Windows scope to SQLite in the profile manager. Preserve unsupported saved JDBC records and reject their mutation/connection before dispatch, while source entry points retain both engines.
- Add explicit, exclusive JSON runtime reports using disposable actual Tk/SQLite, SQL files and CSV checks. Fixed failures and standard-stream-independent startup support the windowed executable.
- Add a pinned Windows x64 one-folder build, isolated actual-EXE verification, file manifest/licenses/archive checksum and CI artifact under Reference conformance. Exact changed-commit build and CI results are recorded separately in Studio status.
- After Windows-specific fixes, local regression ran 501 tests: 488 passed and 13 existing environment checks were skipped. The 63 new tests cover launcher/profile scope (21), isolated diagnostics (20), and build/manifest/archive behavior (22); these overlap the full-suite count. Actual Tk and frozen Windows execution remain separate CI evidence.
- Reject existing final path entries before profile/report creation on Windows; retain exclusive creation and existing-link preservation tests. Normalize test fixture paths/bytes across Windows. Extract complete Tcl/Tk notices from the official combined Python license only after matching pinned upstream notice hashes, and record their provenance.
- [PR #84](https://github.com/EricSeokgon/dbnavi/pull/84) feature commit `38756c39f7f4d03ad672cb06a91ed080957f2cfd` passed [Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48475979209) and [Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48475979212), plus both pull-request workflows. Windows Studio passed 262/263 with one filesystem-specific skip; the Java job passed 498/501 with three Windows-only skips. The actual archived EXE passed frozen runtime, window lifecycle and final-ZIP verification. The downloaded ZIP's 1008 members and SHA-256 matched the CI manifest. Later documentation/main builds have their own exact revision and artifact evidence.
- Product/Core Read versions and release/tag workflow remain unchanged. Installer/signing, native file-dialog/DPI manual QA and frozen Java/PostgreSQL support are separate scopes.

### Prior validation and release scope

- Before RFC-0031, the integrated local regression ran 366 tests: 353 passed and 13 skipped (3 Windows PowerShell and 10 Java wire checks). These local counts do not validate the new SQL-file feature.
- Merge P0 integration in [PR #81](https://github.com/EricSeokgon/dbnavi/pull/81). Exact main commit `b11d82ba94105f40c466d790228fb5b6f8803912` passed [Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48426799703) and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48426799025), including actual SQLite/PostgreSQL Tk and managed PostgreSQL audit. The Java job passed 363 of 366 tests with 3 Windows-only skips; the Windows Studio selection passed 128 tests. This evidence predates RFC-0031 and is not a release or installer.
- Operator Windows evidence separately covers 26 profile tests and the expanded actual Tk SQLite audit/History/statistics lifecycle. Earlier five Tk scripts emitted ten PASS lines; these overlapping scenarios are not added together as independent test counts.
- Operator-provided real Qwen evidence covers the fixed 30-case synthetic SQLite evaluation and a separate Studio read. CLI proposal evidence is not CLI execution evidence. Scope and reviewed results are recorded in [Studio status](docs/STUDIO_STATUS.ko.md); raw operator artifacts are not included here.
- These original increments kept source `0.5.0-alpha.8` and Core Read `0.1.0-draft` at the time. The later alpha.9 source preparation is recorded above; publication requires the exact-commit checks in [the version policy](docs/VERSIONING.md).

## [0.5.0-alpha.8] — 2026-12-09 (development snapshot)

- RFC-0026 explicit local query-history tab with bounded, validated metadata and local operation/status filters.
- Add synthetic change history filtered by session source binding and write policy before the row limit.
- Verify a selected history record using its exact original registered draft in an isolated controller; retain the active workspace and existing readonly receipt reconciliation.
- Harden raw audit history scalar/row-size validation, and add controller plus actual Tk SQLite/PostgreSQL history/recovery checks.
- Refresh Performance comparison controls immediately after pinning a baseline.
- Stored history is not live source evidence. No replay, export/purge, source-write action, approval renewal or new wire/MCP method; model evaluation #24 remains deferred.

## [0.5.0-alpha.7] — 2026-12-09 (development snapshot)

- RFC-0025 opt-in non-executing Studio performance panel, structured table/FK COUNT templates and native plan hierarchy.
- Reuse existing query.explain and diagnostics, with in-memory baseline comparison and separate read/explain audit statistics.
- Add explicit managed-session relational opt-in without saving it or inheriting ambient credentials.
- Add twelve controller tests and actual Tk SQLite/PostgreSQL planning checks.
- No EXPLAIN ANALYZE, raw SQL explain, automated tuning, runtime ranking, export or model call. Model validation #24 remains deferred.

## [0.5.0-alpha.6] — 2026-12-09 (development snapshot)

- RFC-0024 separate synthetic change operator GUI with manual/consented AI amount candidates and private exclusive draft files.
- Actual old-value preview, local approval/rejection, explicit final APPLY and receipt status/recovery using existing engines.
- Reuse trusted host decision callbacks while retaining terminal TTY gates and ordinary Studio read-only contract.
- Add controller tests and actual Tk SQLite/PostgreSQL modal and transactional smoke checks.
- Independent authentication, general/production writes, compensation and actual model evaluation #24 remain separate.

## [0.5.0-alpha.5] — 2026-12-09 (development snapshot)

- RFC-0023 local AI query tab with explicit selected metadata/question consent and existing select/count planner.
- Freeze and display the exact compiled request; separately confirm a one-shot read and show bounded results.
- Add fixed diagnostics and a single explicitly consented QUERY_FAILED correction with fresh context.
- Add fake-model controller and live synthetic SQLite/PostgreSQL Tk tests; no actual model-quality claim.
- No automatic execution, saved model settings, result feedback, new wire operation or write privilege. Model evaluation #24 stays deferred.

## [0.5.0-alpha.4] — 2026-12-09 (development snapshot)

- RFC-0022 five bounded in-memory query tabs with independent SQL/binds/limits/last results.
- Add lexical highlighting, conservative keyword capitalization, explicit metadata completion and input bounds checks.
- Add local returned-result search and Decimal-based numeric display sorting; no new database queries for grid navigation.
- Keep existing read-only backend authoritative. Add ten controller tests and actual Tk SQLite/PostgreSQL editor smoke checks.
- No persisted SQL/history UI, full SQL parser, export, AI/write control or native Windows visual certification. Real model evaluation #24 deferred.

## [0.5.0-alpha.3] — 2026-12-09 (development snapshot)

- RFC-0021 local table/schema search and bounded declared FK diagram in Studio.
- Add ordered composite/self/parallel FK grouping, explicit unnamed target columns, deterministic table cards, edge highlighting and table drill-down.
- Refresh visible metadata before/after collecting; reject malformed/oversized graphs. No row access, inferred cardinality, write or model calls.
- Add ten controller tests and actual Tk SQLite/PostgreSQL ERD smoke checks.
- Native Windows visual QA and real-model evaluation #24 remain separate.

## [0.5.0-alpha.2] — 2026-12-09 (development snapshot)

- RFC-0020 separate local connection profiles, revision-checked CRUD and a desktop connection manager.
- Add actual read connection test, masked per-session JDBC password prompt and isolated subprocess source configuration.
- Disconnect to a fresh workspace with no inherited SQL, binds or result rows. Direct-source CLI retained.
- Add storage/credential-isolation tests and display-backed SQLite/PostgreSQL manager checks.
- No saved passwords, production/remote connections, GUI writes, or independent authenticated approval. Real model evaluation #24 remains deferred.

## [0.5.0-alpha.1] — 2026-12-09 (development snapshot)

- RFC-0019 optional Tkinter desktop read-only workspace using the existing Core Read contract.
- Add source explorer, column/FK metadata, SQL editor, JSON bind values, bounded display grid and responsive single-operation worker.
- Reuse SQLite/JDBC source configuration and optional local query audit; no saved credentials, AI/write controls or new wire operations.
- Add controller tests, Linux display-backed SQLite/PostgreSQL smoke tests and Windows controller/Tk checks. Native Windows visual validation remains future work.
- Real model accuracy remains deferred in #24; independent authenticated approval and general writes remain unsupported.

## [0.4.0-alpha.7] — 2026-12-09 (development snapshot)

- RFC-0018 opt-in synthetic AI change candidate command using the existing local model transport.
- Limit metadata to the fixed PK and intersection of planning/write policies; validate typed request and recheck binding.
- Return unregistered change.plan candidate; no row access, state registration, approval or source write.
- Add fake-model and real synthetic database end-to-end tests with separate review/apply.
- Independent authenticated approval, compensation, production use and real model evaluation #24 remain future work.

## [0.4.0-alpha.6] — 2026-12-09 (development snapshot)

- RFC-0017 unique privacy-minimized source receipts in the same synthetic UPDATE transaction.
- Reconcile local unknown commits only on exact matching receipt; no source write or retry.
- Add bounded local write-history and reconciliation CLI, native receipt privileges and rollback/recovery tests.
- New disposable fixture version required. Compensation, independent authentication and restore-safe recovery remain future work; model evaluation #24 stays deferred.

## [0.4.0-alpha.5] — 2026-12-09 (development snapshot)

- RFC-0016 separate PostgreSQL 16 synthetic writer role and dedicated fixed-schema JDBC worker.
- Bind approved draft to source marker/OIDs and policies, require final confirmation and one-use reservation.
- Lock table and row, recheck actual values, update one bigint amount, verify postconditions, commit/rollback.
- Add live role, constraint, drift, receipt and replay checks. Preserve read-only Core/MCP. No production or general writes.
- Real LLM evaluation stays deferred in #24.

## [0.4.0-alpha.4] — 2026-12-09 (development snapshot)

- RFC-0015 explicit synthetic-only SQLite transactional apply with separate policy and bound v2 review registry.
- Require approved original draft, second terminal confirmation, one-use durable reservation and locked exact old/new checks.
- Commit one UPDATE or rollback; block replay and report uncertain completion without retry.
- Keep Core Read, MCP and JSON change.apply read-only/unsupported. No general or production database mutation.
- Add actual SQLite transaction, rollback, binding, tamper, expiry and receipt tests. Real LLM evaluation remains deferred in #24.

## [0.4.0-alpha.3] — 2026-12-09 (combined alpha.2–3 development snapshot)

- RFC-0014 opt-in local digest registry and read-only exact PK/old-value verification.
- Add change.preview, change.request_approval and change.status plus separate interactive review-change.
- Persist DRAFT/PREVIEWED/PENDING/APPROVED/REJECTED/STALE/EXPIRED status without storing raw row values.
- Recheck current metadata and row before/after operator approval; conditional state transitions.
- No independent authenticated approver, execution token, apply or source mutation. Real LLM evaluation remains deferred in #24.

## [0.4.0-alpha.1] — 2026-12-08 (development snapshot)

- RFC-0013 and optional operator-policy-scoped change.plan for detached typed UPDATE drafts.
- Require complete declared primary keys, explicit expected old/new values and one-row cap.
- Include generated draft ID, bounded expiry, policy/metadata fingerprints and content digest.
- Metadata-only: no row queries, persisted plans, approval, apply, new MCP tools or mutation privilege.
- Add schemas, synthetic policies, SQLite tests and live PostgreSQL planning checks. Model evaluation #24 stays deferred.

## [0.3.0-alpha.9] — 2026-12-08 (development snapshot)

- RFC-0012 local error categories, native EXPLAIN heuristic hints and audit-window statistics.
- Add diagnose, analyze-plan and stats commands; no automatic tuning or index DDL.
- Add optional one-shot QUERY_FAILED replanning and independent interactive execution review.
- Keep policy failures, timeouts and unknown/audit failures out of the correction path.
- Verify fake-model correction and actual SQLite/PostgreSQL plan/history behavior; real model evaluation remains deferred in #24.

## [0.3.0-alpha.8] — 2026-12-08 (development snapshot)

- RFC-0011 optional separate local audit database and bounded query history.
- Record query lifecycle, local interactive review and sanitized operational metadata only.
- Fail closed before dispatch if start logging fails; withhold result when completion logging fails.
- Add init-audit/history CLI and --audit-db on call, ask, mcp-serve; preserve existing protocol.
- Add privacy, failure, lifecycle and live JDBC/MCP integration tests. Real LLM validation remains deferred in #24.

## [0.3.0-alpha.7] — 2026-12-08 (development snapshot)

- Draft RFC-0010 and optional query.explain profile for validated relational requests.
- Return bounded native SQLite/PostgreSQL execution plans without executing the underlying SELECT.
- Preserve existing FK/privilege checks, prohibit caller-provided SQL and ANALYZE.
- Add schema and regression tests, including a SQLite query whose underlying execution would fail.
- Real model quality evaluation remains deferred in #24. Persistent history, automatic fixes and optimizer recommendations remain future work.

## [0.3.0-alpha.6] — 2026-12-08 (development snapshot)

- Draft RFC-0009 and opt-in relational-read/0.1-draft operation.
- Validate one complete visible declared FK, including composite column positions; compile bounded INNER JOIN and grouped integer aggregates on SQLite/PostgreSQL.
- Integrate the structured operation into the review-first local AI planner; no automatic execution or row-to-model transfer.
- Add synthetic authorization, tamper, aggregate and fake-model integration tests.
- Real Ollama/Qwen evaluation deferred in #24. HAVING, multiple joins, query fixer and EXPLAIN remain future work.

## [0.3.0-alpha.5] — 2026-12-08 (development snapshot)

- Draft RFC-0008 and opt-in local OpenAI-compatible model transport.
- Build bounded authorized technical and business metadata context without row sampling.
- Compile structured single-table read plans to bound SQL, with clarification support.
- Add plan-only ask CLI and interactive exact-request confirmation for execution.
- Add deterministic fake-model/HTTP tests, SQLite and PostgreSQL execution checks.
- Preserve Core Read and MCP contracts. No cloud model, automatic retry, write or result narration.

## [0.3.0-alpha.4] — 2026-12-08 (development snapshot)

- Draft RFC-0007 and opt-in operator-owned business glossary file, source-scoped target IDs and provenance.
- Add curated Unicode keyword/alias search and enriched business context via CLI and MCP.
- Suppress unapproved, missing and invisible mappings; revalidate metadata on each request.
- Add independent schemas, synthetic Korean/English examples, authorization and integration tests.
- Preserve Core Read, canonical values and metadata context profiles. No embedding search, data row access or writes introduced by this extension.

## [0.3.0-alpha.3] — 2026-12-08 (development snapshot)

- Draft RFC-0006 and opt-in canonical-values/0.1-draft result profile.
- Preserve PostgreSQL NUMERIC precision/scale, date/time, local timestamp, UTC instant and opaque JSON.
- Distinguish SQL NULL from JSON null; keep existing int64 and binary encodings.
- Share Java/Python codec vectors, schema and PostgreSQL/JSON/MCP integration fixtures.
- Keep default SQL behavior and protocol version unchanged. Added types are projection-only.

## [0.3.0-alpha.2] — 2026-12-08 (development snapshot)

- Implement declared PostgreSQL foreign key metadata, including composite column positions and constraint grouping.
- Suppress targets outside the configured schema, ordinary-table scope, allowlist or database SELECT privilege.
- Reuse the existing Core Read envelope and metadata-context profile through Java wire, Python CLI and MCP.
- Add disposable PostgreSQL visibility and composite-key fixtures and cross-transport tests.
- Keep the Core Read specification at 0.1.0-draft. No write operations or cross-schema relationship discovery.

## [0.3.0-alpha.1] — 2026-12-08 (development snapshot, not a GitHub Release)

- Add optional metadata-context/0.1-draft profile (PR #12).
- Add RFC-0004 scoped object IDs and type hints; RFC-0005 semantic metadata.
- Normalize visible declared SQLite FK edges; PostgreSQL FK discovery remains pending.
- Add optional CLI/MCP metadata context and conformance tests.
- Include verified structured MCP response correction (PR #11): SQLite and PostgreSQL stdio checks passed.
- Preserve Core Read specification 0.1.0-draft; no writes or production support.
- Add version badges, CLI version command, changelog and manual prerelease publishing process.

## [0.2.0-alpha.1] — 2026-12-07 (source snapshot, not a GitHub Release)

- Java 21 JSON Wire and experimental PostgreSQL JDBC adapter.
- Unified CLI and optional MCP backend routing; bounded reads and SQL policy.
- Cross-runtime JSON conformance fixtures.
- Initial main snapshot: official MCP stdio integration fails; see PR #11 for the verified correction.
- Core Read specification remains 0.1.0-draft.

## [0.1.0-alpha.2] — historical development snapshot

- Initial Java/JDBC Core and PostgreSQL adapter, restricted SELECT policy and unit tests.

## [0.1.0-alpha.1] — historical development snapshot

- Core Read specification, SQLite reference, CLI, request/response schemas, governed-write RFC draft.
