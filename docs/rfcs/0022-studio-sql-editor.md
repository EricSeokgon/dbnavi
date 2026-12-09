# RFC-0022 — SQL editor and local result navigation (draft)

Extends the read-only Studio host client in RFC-0019–0021. No new Core Read or
MCP operation, database privilege, SQL grammar, driver connection, AI call
or write path.

## Editor lifecycle
Up to five local in-memory query tabs per workspace. Each holds SQL text,
JSON bind values, row/timeout limits, most recent result/status, result search
and sort settings. Switch tabs explicitly; restore the stored editor state.
The shared editor resets its undo stack on switching (undo history is not
retained across tabs). New tabs are blank with default read limits. Closing
a nonempty tab requires confirmation. Keep at least one tab. Refresh
invalidates result grids in all tabs but retains SQL and bind text; disconnect
destroys the workspace and drops tab state. No file persistence, saved query
history, result export, clipboard integration or secure memory erasure.
All displayed results remain the last executed read, not the current
unexecuted editor contents. No concurrent requests; disable tab changes and
execution actions while the existing worker is busy.

## Local SQL presentation
A bounded lexical helper highlights common ASCII read keywords, numbers,
quoted spans, comments and bind parameters. The formatter performs keyword
capitalization only, preserving whitespace, quoted text and comments.
It refuses ambiguous forms such as unterminated strings, backslashes in
quoted spans, dollar quoting, nested comments, named parameters and
unsupported lexical constructs. It is not a full dialect parser or a
semantic equivalence proof; case-sensitive display labels can change.
Completion is an explicit Ctrl+Space/button action. Suggest at most 50
simple identifiers from the currently visible table list and the most
recently described selected table's columns, in normal unquoted text.
No new metadata calls, row access, join inference, alias resolution or
hidden objects. SQLite inserts quoted identifiers; PostgreSQL retains the
restricted ASCII identifier grammar. Recheck actual access on execution.
Check inputs validates the existing SQL byte limit, JSON scalar bind array,
row and timeout bounds. It does not approve SQL syntax or policy. Run uses
the existing query.read endpoint, with native read-only policy enforcement.

## Result navigation
Search and sort the already returned display strings only. No new database
query, pagination, export, server sort or query rewrite. Sort finite displayed
JSON numbers and supported int64/decimal tags using Decimal, without binary
float conversion; other tags and clipped strings are opaque display text.
Mixed types are ordered by categories (boolean, numeric, string, opaque,
null ascending). Casefold strings for search/sort, stable ordering of equal
keys. Display the number of matching rows versus returned rows and keep
the original backend truncation indication and elapsed time. Search does
not inspect original clipped content. Local results are not equivalent to
database ORDER BY/collation or full-table filtering.

## Verification
Controller tests cover literals, comments, ambiguous syntax, visible
completion scope, input limits, tab isolation and exact numeric sorting.
Tk display tests exercise independent tabs, formatting, explicit completion,
result navigation, refresh and existing read policy with synthetic SQLite and
PostgreSQL. Windows controller checks remain; native visual QA and packaging
are separate. Actual model evaluation #24 remains deferred. Related #64,
parent #9. A local audit/history viewer remains a later Studio increment.
