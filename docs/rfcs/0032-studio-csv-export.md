# RFC-0032 — Export the displayed Studio result as CSV

Status: implemented; local regression and exact feature-commit CI verified (Unreleased) · 2026-12-10

## Problem and scope

SQL workspace can display a bounded result and search/sort those returned cells,
but cannot save that view. Add **Export displayed CSV** for the current SQL tab.
Export only the existing `QueryGrid` display cells in their current search/sort
order. Do not execute another query, fetch more rows, recover raw database values,
invoke a model or append audit events. This is an explicit local host action;
Core Read `0.1.0-draft`, backend authorization and source version `0.5.0-alpha.8`
remain unchanged. Record the feature under Unreleased without a release/tag.

The CSV is a copy of the bounded display, not the entire database table, a raw
database dump or a typed import/round-trip format. SQL files under RFC-0031 and
metadata-only History remain independent. This increment does not export SQL,
binds, source configuration, credentials, AI proposals or hidden/unreturned rows.
Values already visible in result cells remain part of the requested export.

## Exported data and display semantics

Use the same visible-row selection and ordering as the SQL result grid. Search
matches existing display strings; sorting uses the existing display sort rules.
Export all matching returned rows, including rows outside the current scroll
viewport. Selection or scrolling alone does not restrict export. Column order
and names come from `QueryGrid.columns`, excluding UI sort-arrow decorations.

Preserve the display representation:

- JSON string quotes distinguish strings from numbers, empty strings and `null`.
- `null` remains its display text; typed-value tags remain their displayed JSON.
- Control/bidi/nonprinting escapes remain visible escape text, not decoded control
  characters or spreadsheet directives.
- ` … [clipped]` markers and already clipped cell/header text remain clipped.
  Export must not request or reconstruct the missing original content.

CSV quoting and the formula-prefix rule below are the only serialization changes.
Do not cast values to spreadsheet numbers, remove JSON quotes, flatten typed tags,
normalize NULL to an empty field or claim exact original database values.

Keep the existing maximum of 200 returned rows and 128 columns. Validate grid
shape, display strings, row counts and filter/sort arguments before export. A
valid result with zero matching displayed rows may produce a header-only CSV;
an absent or malformed result is not the same as zero matching rows.

## CSV encoding and spreadsheet interpretation

Write UTF-8 with a BOM, comma-separated fields, `csv.QUOTE_ALL` double-quote escaping
for every field and CRLF record terminators. The BOM is for this CSV output format; it does not
change RFC-0031's SQL-file encoding. Unicode display text is retained. Use a CSV
serializer, not string concatenation, for commas, quotes and embedded characters.

Apply a leading apostrophe to formula-looking display cells and headers before
CSV quoting. Check the first character after `lstrip()` for ASCII `=`, `+`, `-`,
`@` and fullwidth `＝`, `＋`, `－`, `＠`; also protect any raw tab, CR or LF in the
leading whitespace run (for example, a space followed by a tab).
Preserve the original display string after the added apostrophe. Only data cells
that exactly match an ASCII JSON negative number are exempt: no leading/trailing
whitespace, nonnumeric suffix, fullwidth sign, `NaN` or infinity. The numeric
grammar is `-(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?` with a full-string
match. Headers have no numeric exception. Count prefixed fields, including headers,
and report that count in the confirmation when it is nonzero. Do not remove suspicious characters.

This reduces common spreadsheet formula interpretation but is not a universal
spreadsheet security guarantee. It can add a visible apostrophe and does not
force spreadsheet applications to preserve every numeric/date-looking display
string as text. Before choosing a destination, tell the user about the display-text
format and any added apostrophe prefixes. Document the mitigation's limitations in
the SQL guide; the confirmation is not a universal-safety assurance.

## Availability and confirmation flow

Use two validation stages. Button readiness checks that the current tab has a
`QueryGrid`, that the existing local search/sort validation passes, and that the
workspace is neither busy nor closed. A retained result may be exported without
an active database connection. With no result, failed local filter/sort validation,
busy work or a closed workspace, disable the control and reject direct callback
attempts before file dialogs or I/O. Readiness does not serialize the result or
inspect a destination on every control refresh.

The normal Studio client already validates returned grids. On an explicit export,
the CSV builder independently validates the complete row/column shape, counts,
display strings, options and byte bounds before the first confirmation dialog or
destination I/O. A malformed or oversized result is rejected at this final stage;
the readiness check does not claim every such condition disables the button.

On an explicit export request, capture the validated display view. Before opening
the file dialog, show a confirmation containing:

- The displayed row count and the number of rows in the returned result.
- When the server/result reported truncation, explain that the file contains only
  returned matching rows and does not fetch additional rows.
- The display-text representation, including JSON quotes/tags, escaped controls
  and possible clipped text, with no recovery of hidden raw content.
- When any field is prefixed, explain the added leading apostrophe and report the
  total number of prefixed fields, including headers.

The row counts and display-text explanation are always present. Do not add a
redundant `truncated=false` or zero-prefix line when those conditions do not apply.

Use the same captured view for these counts and the serialized file. A changed
view must not silently replace what was confirmed. After every dialog, recheck
the current tab, grid identity, search/sort state, and closed/busy state; changed
state aborts before subsequent file I/O. Cancelling the scope notice
does not show the file dialog. After confirmation, show the save dialog for a
`.csv` path. If the target already exists, obtain a separate overwrite decision
bound to its observed file snapshot, then recheck before replacing it.

Cancel, validation failure, file conflict and success all preserve SQL text and
its dirty baseline/file binding, binds and limits, result/grid/filter/sort state,
and AI proposal/consent state. Export success may update a local status message;
it does not become a query result, model action or audit event.

## Destination and atomic save

Require a case-insensitive `.csv` suffix, an existing parent directory and a regular
file destination. Reject selected symlinks, detected multiple hardlinks and other
nonregular entries. New targets are allowed; parent directories are not created.
Use `MAX_CSV_BYTES = 16 MiB` for the final BOM/CSV byte output and bounded raw
snapshot/hash validation of an existing destination. This is independent of the
200-row/128-column display bounds and SQL files' separate 16 KiB limit. An existing
target beyond the CSV byte bound is refused even when overwrite is requested.
An existing CSV target is observed as bounded raw bytes for conflict detection;
it is not decoded as UTF-8 or parsed as CSV before an explicitly confirmed overwrite.

Protect known configured SQLite source, audit, profile-store, glossary and
wire/driver JAR paths, plus every currently open SQL tab's associated file path.
Check canonical equality and detected same-file aliases before reading/overwriting
the target and again at commit. Protection is supplied by trusted host state; it
does not require a source call or new protocol field.

An overwrite confirmation applies to the observed target only. External edits,
deletion, replacement, changed links/protection or a previously absent target
appearing before commit must stop the save. Never silently refresh a snapshot to
overwrite a different file. Exporting again is a new explicit request and does
not reuse an earlier overwrite permission.

Write the complete UTF-8 BOM/CSV bytes to an exclusively created temporary file in
the same directory, finish and close the write handle, validate the completed
temporary file and recheck the destination before atomic replacement. Capture
needed metadata after closing the writer so Windows timestamp changes do not
produce stale snapshots. Clean up temporary files on failure; do not truncate an
existing destination in place or report a failed write as successful.

The boundary is operator-controlled local files. These checks do not claim an
OS-level defense against a hostile concurrent filesystem replacement, universal
crash durability or network-filesystem guarantees. The application makes no
network-client call, but it does not detect/block mounted network filesystems or
Windows UNC paths used through OS file APIs.

## Compatibility and trust

The existing SQL execution, display bounds, model consent, profile/audit schemas,
SQL-file lifecycle and Core Read/MCP capabilities do not change. The new action
persists only values the user explicitly chooses from the displayed result view.
Database text remains untrusted content; CSV export grants it no application,
database or model execution authority. Spreadsheet interpretation is a separate
consumer behavior with the limited mitigation described above.

## Verification

- Serializer round trips through a CSV parser: UTF-8 BOM, CRLF, Unicode, commas,
  quotes, duplicate/header names, JSON display strings, `null`, typed tags, escaped
  controls and clipped markers. Verify the representation without raw-value reads.
- Search/sort order, zero matching rows/header-only output, row/column/text/output
  bounds, malformed grids and invalid filters before destination I/O.
- Formula-looking headers/cells, whitespace/control prefixes, exact negative
  numeric exceptions and nonnumeric/formula suffixes under the finalized rule.
- Filesystem validation, suffixes, protected configured and open-SQL paths/aliases,
  explicit overwrite, external modification/deletion/replacement, a new target
  appearing, link/nonregular refusal, atomic failure and temporary cleanup.
- Headless callback coverage for availability, explicit confirmation counts and
  format warnings, each cancellation, state preservation, and no query/model/
  network-client/audit dispatch.
- Actual Tk SQL workspace smoke for filtered/sorted export and unchanged query
  state with disposable SQLite and PostgreSQL results; no automatic requery.

The local full Python suite ran 438 tests: 425 passed and 13 existing environment
checks were skipped (3 Windows PowerShell and 10 Java wire checks). The Studio
selection passed 200 tests, including the new 24 CSV helper and 13 UI tests.
These overlapping selections are not added together. Compile and whitespace
checks also passed. Actual Tk/live PostgreSQL were not run in this development
environment; their execution evidence comes from the feature-commit CI below.

[PR #83](https://github.com/EricSeokgon/dbnavi/pull/83) feature commit
`8f6e53f3271b90f810000734e5de4766cb7c6ba5` passed
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216299) and
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216224)
CI. Windows Studio passed 200 tests. The Java job ran 438 tests, passing 435 with
3 Windows PowerShell checks skipped; actual Tk displayed-CSV and SQL-file paths
passed on both disposable SQLite and PostgreSQL, together with existing managed
audit, performance, history and governed-change regression. The same feature
commit's PR workflows also passed, as linked in [Studio status](../STUDIO_STATUS.ko.md).

These links identify the tested feature commit, not a later documentation revision
or an unspecified main commit. Prior SQL-file evidence remains historical and is
not substituted for these CSV checks. Windows controller tests, actual Linux Tk
and operator Windows manual checks remain distinct; native Windows file-dialog
and display-scale usability is a separate follow-up.

## References

- [Studio SQL editor](0022-studio-sql-editor.md)
- [Studio SQL files](0031-studio-sql-files.md)
- [SQL workspace guide](../STUDIO_SQL.ko.md)
- [Version and release policy](../VERSIONING.md)
- [OWASP CSV Injection](https://community.owasp.org/attacks/CSV_Injection)
- [OWASP WSTG CSV Injection](https://wstg.owasp.org/latest/11-Injection/20-CSV_Injection/)
