# RFC-0031 — Explicit local SQL files in Studio

Status: implemented; local and feature-commit CI verified (Unreleased) · 2026-12-10

## Problem and scope

Studio SQL tabs currently keep their text only in memory. Add explicit **Open SQL**,
**Save SQL** and **Save SQL as** actions so an operator can keep a query between
sessions. This is a local editor feature under the unchanged source version
`0.5.0-alpha.8` and Core Read `0.1.0-draft`; it is not a release or a new wire method.

Only the current tab's SQL text is read or written. Bind values, row/time limits,
result rows, search/sort state, model proposals, connection credentials and
source/profile configuration are not serialized. Opening or saving does not
execute SQL, dispatch a database/model request, call a network client, append
audit events or authorize a later read.
Existing backend validation, metadata-transfer consent and execution review remain
authoritative. Result export, SQL history/replay, automatic session restore and
general SQL parsing are outside this increment.

## File format and validation

- The operator explicitly chooses a local file. Its suffix must be `.sql`, case
  insensitive. Dialogs may offer `.sql` as the default suffix; the helper still
  validates the resulting path. Files are not discovered or opened automatically.
- Read UTF-8 strictly, accepting one leading UTF-8 BOM. Bound the input file to
  `MAX_SQL_BYTES` (16 KiB), including any BOM, before decoding; do not read an
  unbounded file into memory. Saving writes UTF-8 without adding a BOM and applies the
  same 16 KiB text-byte bound.
- Empty SQL text is a valid editor file. Reject NUL and invalid UTF-8/Unicode.
  File acceptance is not a SQL syntax, policy or execution check. Do not rewrite
  SQL, execute directives, expand variables or import connection settings.
- Existing selected files must be regular files, not symlinks or files with
  detected multiple hardlinks. Reject directories and other nonregular entries.
  Normalize the existing parent directory and require it to exist; do not create
  directory trees. Check the selected entry before following/resolving it.
- Protect all known configured SQLite source, local audit, profile-store,
  glossary and wire/driver JAR paths. Open and save must reject resolved-path equality and
  detected same-file aliases to these protected files. Repeat these checks at
  the operation boundary, including immediately before a write is committed.

The protected set is passed explicitly through the trusted host/client
`protected_paths` interface, not a new protocol field. Disconnecting does not
remove the file protections associated with that editor workspace. No source
connection or database metadata discovery is needed to collect it.

## Per-tab state and dirty indication

Each tab owns its SQL file path, the last successfully opened/saved text, and a
snapshot sufficient to detect external changes to the associated file. A new
tab has no path and an empty saved-text baseline. A visible `*` marks SQL text
that differs from that baseline; returning to the saved text clears the marker.
Editing binds or query limits alone does not mark the SQL file dirty.

Do not attach another tab's path or baseline when switching tabs. A successful
Save updates only the selected tab's path/snapshot/baseline and clears its dirty
marker. Successful Open replaces the current tab and establishes a clean file
baseline. File failure or dialog cancellation preserves existing editor state.

## Open SQL

Open uses the current tab. Choose and fully validate the candidate file before
asking to replace unsaved SQL; an invalid candidate must not discard current
text or trigger an unnecessary save. If the tab is dirty, offer **Save / Discard /
Cancel**. Save must succeed before proceeding. Discard permits replacement only
after the open succeeds; Cancel stops the action.

After the unsaved-text decision, revalidate the chosen file before applying it.
A Save/Save As decision may have changed that same file, and external edits may
also have occurred. Load a freshly validated file or stop without replacing the
tab; never apply stale pre-dialog bytes with an outdated file snapshot.

Successful Open sets the SQL text/path/baseline, resets binds to `[]`, row limit
to `100`, database timeout to `1500`, and clears the prior result, result status,
search and sort state. No prior connection, result or execution permission is
imported. An aborted Open preserves those values; an explicit Save that already
succeeded remains saved on disk.

## Save SQL and Save SQL as

Save uses the tab's associated file. A tab without a path invokes Save As. Save
As lets the operator choose another `.sql` path. An existing target requires an
explicit overwrite confirmation; cancellation preserves both files and tab state.
The confirmation applies only to the observed target, not to a later replacement.

Before overwriting an associated or confirmed existing file, compare its current
identity/content/change state with the recorded snapshot. A deleted, replaced,
externally modified, linked or newly protected target blocks the overwrite. A
previously absent Save As target that appears before writing is also a conflict.
Report a local file conflict and let the operator explicitly reopen or select
another destination; do not silently refresh the snapshot and overwrite.

Validate the SQL text and target before writing. Write the full UTF-8 content to
an exclusively created temporary file in the same directory, complete the write,
recheck the destination and use atomic replacement. Remove the temporary file on
failure. A failure before replacement must preserve any existing destination and
must not mark the tab saved. Refresh the tab snapshot only after successful save.
Do not truncate the original file in place or write database files as a fallback.

Atomic replacement avoids ordinary partial-file saves. It is not a guarantee of
crash durability or a defense against a hostile process replacing filesystem
entries between checks. This feature is for operator-controlled local files.

## UI and lifecycle

The three file actions are available with or without an active database connection,
provided the workspace is not busy or closed. Their callbacks recheck those guards.
File dialogs do not start a source/model worker. Local file failures receive clear
editor guidance; raw backend errors and credentials are not used in those messages.
Bind Ctrl+O, Ctrl+S and Ctrl+Shift+S to Open, Save and Save As in the SQL editor
widget only, so typing in AI or other panels does not invoke SQL-file actions.

Closing a dirty tab, closing the workspace/window or disconnecting prompts
**Save / Discard / Cancel** for affected unsaved SQL. A cancelled dialog, cancelled
Save As or failed Save cancels the destructive lifecycle operation and preserves
all tabs and their contents. Do not remove an earlier tab or clear its text before
all affected tabs have resolved their prompts. Explicit saves completed before a
later cancellation stay on disk; this is not a rollback of user-requested saves.
For closing an individual clean tab that still has binds or a result grid, retain
the existing local-state discard confirmation. Do not show that second prompt
after a dirty-SQL Save/Discard decision; a clean saved-SQL-only tab can close
directly under the existing keep-one-tab rule.

On a successful disconnect/close, retain the existing source/session cleanup and
result disposal rules. Save/Discard/Cancel decisions concern SQL text only and do
not persist results, binds, model settings, credentials or audit history. The
existing maximum of five tabs and keep-one-tab rule remain unchanged.

## Compatibility and trust

No Core Read/MCP method, SQL grammar, backend limit, profile/audit schema or model
contract changes. SQL files are explicit plain text, independent of local History's
metadata-only records. User-entered SQL may itself contain sensitive text; the file
feature stores exactly that chosen text and does not classify or redact it.
File operations use the OS filesystem APIs. They do not detect or block mounted
network filesystems or Windows UNC paths; the absence of an application network
client call is not a guarantee that the OS performs no network I/O. Operators
choose the trusted local files within this feature's scope.

Canonical paths avoid platform alias mismatches, including Windows short names,
while final-entry link checks and same-file comparisons preserve file separation.
Do not weaken these checks to string-only comparisons or broaden permissions when
a file operation fails. Filesystem races beyond these documented checks remain
outside the trusted-local threat model.

## Verification and completion evidence

Filesystem and state tests must cover UTF-8/BOM, byte bounds, empty text, NUL and
invalid encoding, case-insensitive suffixes, cancellation/failure state retention,
dirty baselines, independent tab paths, existing-target overwrite confirmation,
external modification/deletion/replacement, symlink/hardlink/nonregular rejection,
protected files and aliases, temporary-file cleanup and atomic-save failure.

Headless UI tests must exercise the actual callbacks and Save/Discard/Cancel
branches, disconnected availability, busy/closed guards, Open's reset behavior,
multi-tab cancellation and the absence of source/model/audit execution. Preserve
the existing read-only and result-isolation tests.

Extend the actual Tk smoke to open/save/reopen a disposable SQL file, edit and
observe the dirty marker, verify unsaved cancellation and execute only through
the existing explicit read action. Run the required full Python suite and the
actual SQLite/PostgreSQL Tk paths for the changed commit. Headless tests, an older
CI result or the presence of smoke code do not establish native display or live
PostgreSQL success. Record completed evidence in [Studio status](../STUDIO_STATUS.ko.md)
and keep operator Windows manual checks distinct.

### Local implementation validation

The integrated local suite ran 401 tests in 24.324 seconds: 388 passed and 13
were skipped (three Windows PowerShell and ten Java wire tests). The Studio
selection passed 163 tests, including 20 filesystem tests and 13 headless UI
tests; those 33 file/UI tests also passed as a separate selection. These are
overlapping selections, not additional independent totals. Whitespace and Python
compile checks passed.

This development environment did not run a display-backed Tk or live PostgreSQL
test. Those results come from the feature-commit CI below, independently of the
successful P0 baseline. Operator Windows native/manual checks remain separate.

### Feature-commit CI validation

[PR #82](https://github.com/EricSeokgon/dbnavi/pull/82) feature commit
`8c2a642c5c6e23bc52d0af2dd471a76cba56f1cc` passed
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824207)
and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824283).
Windows Studio passed 163 tests. The Java job ran 401 tests: 398 passed and three
Windows-only checks were skipped. Actual Tk SQL-file paths passed with synthetic
SQLite and PostgreSQL, alongside connection/audit, performance, history and
synthetic-change regression. These overlapping selections are not added together.

The links identify the tested feature commit. A later documentation-only revision
is checked again remotely without treating these links as a result for a different
commit. No release/tag or Windows installer is created by this increment.

## References

- [Studio SQL editor](0022-studio-sql-editor.md)
- [Studio connection profiles](0020-studio-connections.md)
- [Managed profile audit](0030-studio-profile-audit.md)
- [SQL workspace guide](../STUDIO_SQL.ko.md)
- [Version and release policy](../VERSIONING.md)
