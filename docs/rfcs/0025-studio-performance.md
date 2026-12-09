# RFC-0025 — Studio non-executing performance analysis (draft)

Extends the local read-only Studio using RFC-0009/0010/0011/0012. No new
wire or MCP operation, native SQL grammar, model call, execution authority
or tuning write path. Core Read remains 0.1.0-draft.

## Configuration and scope
Explain is disabled by default. Direct Studio uses the existing operator
DBNAVI_RELATIONAL_READ=1 configuration. Managed Studio may explicitly launch
with --profile-db PATH --enable-query-explain; the optional flag is passed
to each read session, never saved in its profile. Managed SQLite enables
the existing relational extension; isolated JDBC read_config may include
only the existing relational flag in addition to its reader settings.
Ambient relational/writer settings remain excluded in managed mode.
The StudioClient discovers the profile and operation; its ordinary dispatcher
and AI metadata facade retain exactly their prior four Core Read methods.
A separate Performance controller dispatches only query.explain.
No production or untrusted source support.

## Structured input and plan retrieval
The panel accepts the exact RFC-0009 params JSON object (not a request
envelope or SQL), at most 32 KiB, max_rows 1–200 and timeout 1–5000 ms.
A selected visible table yields an explicit COUNT(*) template. A selected
ERD constraint may yield a COUNT(*) template for the declared complete
non-self FK join with named endpoints. Editing/replacing parameters never
runs a query. The underlying relational row limit is not a plan line limit.
Before dispatch, re-discover read capabilities and visible object identities
and describe the selected one or two tables. Validate types, FK pairs and
request shape with the existing relational compiler, then dispatch only
the structured params to the authoritative engine. The engine independently
validates current schema and permissions. Independent metadata requests
are not an atomic snapshot. No raw SQL, ANALYZE, arbitrary join predicate,
index DDL, automatic execution or retry. Planning itself can consume
resources and acquire locks. Existing per-call and process time budgets
apply; this is not a hard total elapsed deadline.

## Plan presentation
Use the existing non-executing result and diagnostics contract. SQLite's
native parent IDs form the tree; unresolved or cyclic references are shown
as flat rows, duplicate IDs rejected. PostgreSQL FORMAT TEXT indentation
is a best-effort hierarchy of cost-bearing lines with other detail attached
to preceding nodes where possible. It is not a parsed native optimizer AST.
The existing diagnostic classifier counts returned lines in scan,
index_access, sort_or_temp, join, aggregate and other categories and
generates fixed review hints. SQLite does not necessarily expose separate
join/aggregate labels. Counts are heuristic, not complete physical
operator counts. Display native plan text locally with control escaping
and clipping. It may contain table/index names or predicate values. The
original plan row cap and truncation are displayed; planning elapsed
includes metadata/planning and is not actual SELECT runtime.
No model, external transmission, save/export or EXPLAIN ANALYZE.

## Baseline comparison
Pin a plan in memory and compare it with the latest plan in the same
workspace. Show exact canonical typed request equality, returned plan
row equality, line counts, truncation and label-category count deltas.
Different requests are explicitly indicated. Same-request equality does
not prove identical data/statistics, schema incarnation or optimizer
conditions. No cross-engine cost comparison, runtime comparison, estimated
speedup or automatic winner. A failed explain removes the current plan,
and source refresh/disconnect removes current and baseline. No persistence.

## Local statistics
If the direct Studio service is explicitly wrapped by AuditedService with
an initialized AuditStore, allow a bounded latest-100-record window query
to that local store only. Validate the complete window and calculate
separate read (query.read/query.relational) and query.explain statistics
with history_stats. Show sample count, classified success/failure/denial,
mean, P95 and max host elapsed, not actual engine runtime. The file may
contain multiple sources/transports: no claim that it describes only the
current connection or all history. No new audit writes except the existing
opt-in wrapper's query.explain record. Managed profiles still have no
configured audit store. No raw SQL, result rows or model prompts in stats.

## Verification
Controller tests exercise actual SQLite non-executing plans, FK scope,
capability changes, invalid plan shapes, native/heuristic hierarchy,
baseline/reset and bounded statistics. Tk display-backed tests exercise
both actual SQLite and managed PostgreSQL plans. Windows controller tests
are included; native Windows visual QA remains separate. Model validation
#24 remains deferred. Related #73, parent Studio #9.
