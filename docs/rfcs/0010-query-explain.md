# RFC-0010 — Non-executing relational query explain (draft)

Profile: query-explain/0.1-draft. Core Read specification remains 0.1.0-draft.
The optional operation query.explain is advertised together with the relational
profile when the operator enables DBNAVI_RELATIONAL_READ=1. Default is off.

## Request and execution semantics
Use the exact structured relational params from RFC-0009. The same native
authorization, current ordinary-table metadata and complete FK-pair validation
apply before compiling. No caller-provided SQL or explain options are accepted.
SQLite prepends EXPLAIN QUERY PLAN to the compiled statement; PostgreSQL prepends
EXPLAIN (ANALYZE FALSE, COSTS TRUE, FORMAT TEXT). Bound filter values remain
parameters. PostgreSQL binds the original relational row limit; SQLite's
relational query limits results at the cursor and has no SQL LIMIT in this path.
The underlying SELECT is not executed; no EXPLAIN ANALYZE, index creation or
automatic query rewriting. Planning can still acquire locks, consult statistics
and consume resources; the existing timeout is best effort, not a hard deadline.
Use only trusted schemas and synthetic/sanitized data in this preview.

## Result contract
The response uses the common envelope with a result matching the extension
schema. profile, dialect and plan_format distinguish engine-native plans.
analyze=false and execution_performed=false describe the underlying SELECT,
not the planning command itself. columns and rows contain plan output, not
query result rows. row_count counts plan rows, never selected data rows.
The independent plan cap is 200 rows and the existing 256 KiB row/column
budget; truncated indicates omitted plan output. elapsed_ms includes metadata
and planning, not actual query runtime. SQLite emits its four native plan
columns; PostgreSQL emits one text column. The optimizer output is engine
and version dependent; no portable cost scale, actual row counts, or speedup
claims. Plan text may include object/index names and caller predicate values.
Treat output as untrusted data; no model or external transmission is made.

## Integration
The CLI call operation accepts this extension request without a model.
A client may construct it from an existing query.relational proposal by changing
the method; it must keep execution approval separate. No new MCP tool is added
in this increment. Real model accuracy remains deferred in #24.

See [request schema](../../spec/extensions/query-explain/request.schema.json),
[result schema](../../spec/extensions/query-explain/result.schema.json) and
[SQLite example](../../spec/extensions/query-explain/sqlite.example.json).
Related: #28. Query fixer, persistent history, actual runtime analysis,
and index recommendations are separate work.
