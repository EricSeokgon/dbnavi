# RFC-0033 — Studio desktop launcher and Windows SQLite portable preview

Status: implemented; exact feature-commit Windows portable and SQLite/PostgreSQL CI verified · 2026-12-10

## Problem and increment

Studio currently requires a Python environment and an explicit CLI source or
profile-store command. Provide a small desktop start window and a Windows x64
one-folder portable ZIP that can start without a separately installed Python.
The portable preview supports the existing SQLite read workspace. Existing source
CLI/Studio JDBC support remains unchanged; frozen Java loading needs separate
implementation and actual frozen PostgreSQL validation before portable support.

This increment does not alter Core Read, source/package versions, database
authorization, model consent, reviewed execution, or the release/tag workflow.
It produces a tested CI artifact, not an installer or a signed release.

## Desktop entry

Add `dbnavi.studio_launcher` and the `dbnavi-studio` GUI entry point. With no
arguments, show **Open profile store**, **Create profile store**, and **Close**.
The title is `DBNavi Studio — Start`. An optional Explain checkbox is off by
default and maps to the existing managed-profile opt-in.

Opening validates an existing selected store through `ProfileStore` before
launching the existing connection manager. Creation is a separate explicit file
selection, uses the existing exclusive `init_profile_store`, and never overwrites
an existing destination or silently creates parent directories. Failed or
cancelled choices leave the start window available. No default path is guessed,
no last-store path or credentials are persisted, and no source/model is contacted
by the start window. Paths passed to the manager are absolute.

Accept `--profile-db PATH` for an explicitly selected existing store and
`--enable-query-explain` for the existing managed opt-in. Help/version and startup
failures must work when `sys.stdin`, `sys.stdout`, and `sys.stderr` are absent.
Use fixed public GUI error text; do not expose raw exceptions, credentials, or
environment dumps. If Tk cannot initialize on Windows, a small native error
message may report that fixed startup failure.

The GUI entry is not a generic CLI proxy. Existing `python -m dbnavi` commands
remain available in source installations with their existing approval rules.

## SQLite portable capability boundary

Add an explicit `supported_engines` option to the profile manager, defaulting to
the existing SQLite/JDBC pair. The frozen launcher supplies SQLite only. Its
engine choice and status explain that scope, and attempts to save/test/open/delete
an unsupported selected profile are rejected before profile/source/model dispatch.
Existing JDBC profiles may be displayed and remain intact; a New action creates a
separate SQLite profile. Merely opening a store must not rewrite, migrate, delete,
convert, or connect unsupported profiles. Unfrozen entry points preserve both engines.

The first frozen package has no Java/JAR or model-server payload and does not
launch external Java. The normal loopback model settings and explicit consent
remain available for an independently running local server, without asserting
new real-model quality results.

## Explicit runtime diagnostics

Accept `--check-runtime REPORT.json` as a separate diagnostic operation, mutually
exclusive with profile/Explain launch options. It writes one small structured
report to a new file, using exclusive creation and an existing parent directory.
An existing report is preserved. Invalid report paths or arguments fail before
any GUI/source work; no arbitrary module/command or user source is accepted.

The operation creates its own temporary directory and disposable synthetic
SQLite/profile/SQL/CSV files, exercises actual Tk start/manager/workspace paths,
read-only query, SQL file save/open, CSV export, and orderly close. Dialog choices
are automated inside the diagnostic only. It must never contact a model or Java,
read a user source, or alter a user profile. All temporary resources are closed
and cleaned. The report contains a schema/version, frozen/runtime versions,
named check outcomes and a fixed failure category, without paths, SQL, row data,
raw tracebacks or environment values. Exit codes distinguish success from failed
diagnostics or rejected report/arguments; the operation never waits for a user
dialog. The same diagnostic may run unfrozen, but only a report with
`frozen=true` from the packaged EXE establishes frozen-runtime evidence.

## Windows build and artifact

Build on Windows with Python 3.12 x64 and pinned PyInstaller 6.22.3. Use one-folder
output, the standard `_internal` layout, the windowed bootloader, and no UPX.
Collect only application code and required runtime dependencies through the
normal analyzer/hooks; do not recursively copy the repository, databases,
credentials, evaluation output, models, or JARs.

The build job belongs to the existing Reference conformance workflow, so its
success is included in the existing exact-main CI gate. A build directory must
be new; do not clean or overwrite operator directories. Record the actual
checkout SHA (including a PR merge checkout when applicable), product version,
Python/PyInstaller/platform/architecture, scope and per-file hashes/sizes.
Include project and collected runtime license notices, usage instructions, a
verification report and an outer archive checksum. Provenance does not imply
byte-reproducible builds or code signing.

Copy/extract the bundle outside the checkout to a path containing spaces and
Korean characters. Remove Python/Tcl environment overrides and Python from PATH,
use a different working directory, and execute that EXE's diagnostics with a
bounded process timeout. Verify frozen=true, Tk/SQLite loading, GUI lifecycle,
query/SQL/CSV behavior and report shape. Also exercise no-argument start and
explicit existing-store launch in the same EXE, closing only that child process's
window. The archived files must match the tested bundle. Upload only after these
checks succeed and publish the actual archive SHA-256 and exact artifact link.

Artifacts have an explicit retention period and GitHub authentication/access
requirements; document these. Do not publish a release or version tag. Windows
SmartScreen/signing, installer/uninstaller, ARM64, frozen PostgreSQL, native file
dialog/DPI/accessibility manual QA and auto-update remain separate work.

## Verification

Add meaningful headless launcher/manager-boundary tests, report-exclusive/error
tests, build/manifest validation tests, actual source Tk diagnostics and actual
frozen Windows diagnostics. Cover cancellation, wrong/missing/existing store,
no implicit initialization/connection, unsupported saved JDBC, absence of standard
streams, path changes, non-ASCII/spaced paths, report conflicts, bounded failures,
archive membership and preserved existing files. Run the full regression and
existing SQLite/PostgreSQL workflows. Attribute all results to exact commits;
source tests cannot substitute for frozen executable validation.

Feature commit `38756c39f7f4d03ad672cb06a91ed080957f2cfd` in
[PR #84](https://github.com/EricSeokgon/dbnavi/pull/84) passed
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48475979209)
and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48475979212),
including the actual archived Windows EXE and source Tk SQLite/PostgreSQL paths.
The same head's pull-request workflows passed as well. These links identify the
tested feature revision; later documentation and main revisions are checked separately.

## Primary build references

- https://pyinstaller.org/en/stable/usage.html
- https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html
- https://pypi.org/project/pyinstaller/6.22.3/
- https://github.com/actions/upload-artifact/blob/main/README.md
- https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts
