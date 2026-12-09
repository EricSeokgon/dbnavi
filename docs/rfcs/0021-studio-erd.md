# RFC-0021 — Studio filtered explorer and declared FK diagram (draft)

Extends the read-only Studio workspace in RFC-0019/0020. No new Core Read or
MCP operation, database privilege, model call, SQL generation or row access.

## Explorer and scope

Filter the already discovered visible ordinary tables by a casefolded substring
of table name, schema or schema.table. An empty search matches all visible
tables. Search is local, not a database catalog query. Build ERD for filtered
tables requires 1–12 matches; narrow the filter if the list is larger.
The operation explicitly describes only the selected names. The temporary
controller refreshes capabilities and visibility before and after describing,
checks exact object identity for the selected set, and leaves the existing
workspace controller untouched on failure. Native authorization remains with
the existing adapter. The graph is a bounded point-in-time presentation of
independent metadata calls, NOT an atomic schema snapshot or proof of current
permissions. Refresh/rebuild after schema or permission changes.

## Relationship semantics

Use only the declared FK pairs returned by schema.describe. Group pairs by
source table and constraint ID, sort by zero-based position and require
contiguous positions, consistent target, distinct source columns and valid
explicit target columns inside the selected scope. Preserve composite keys,
parallel constraints and self-references. Nullable target column names in
SQLite implicit REFERENCES declarations are shown as implicit/not named;
do not infer target PK columns or relationship cardinality. Preserve declared
PK positions and native column types. A missing or inconsistent endpoint
inside the selected scope fails closed. Count visible constraints pointing
outside the selected subset, without describing those tables; do not count
or reconstruct relationships hidden by the adapter. No naming-convention
inference, cross-source or cross-schema graph expansion, uniqueness/cardinality
claims, row profiling or actual join generation.

## Diagram presentation and bounds

Use a deterministic vertical stack of table cards, with one directed routing
lane per declared FK constraint (child to referenced table). Cards show
columns, PK position and FK membership reported by metadata, including
membership of a declared FK pointing outside the selected subset. Long
labels are presentation-clipped; full table metadata remains available
in Table details, and the selected relationship's ordered pairs appear
in a scrollable detail grid. Select a relationship to highlight its edge;
double-click a table card to obtain fresh table details. Parallel lines
may overlap, so the relationship grid remains the exact list of constraints.
No automatic execution, export, editing or saving diagrams.

Graph limits: 12 tables, 384 columns, 64 displayed constraints and 192 displayed
pairs, in addition to the existing controller's per-table and wire limits.
Collection has a 45-second best-effort total budget checked between existing
bounded calls; an in-flight native metadata request cannot be interrupted
and may exceed that target. No concurrent metadata requests or hard cancel.
On refresh or filter change discard the previous diagram and table details.
Failure during graph collection leaves no diagram. Independent metadata calls
may still miss concurrent DDL changes; snapshot consistency is not guaranteed.

## Verification

Controller tests exercise SQLite actual metadata (explicit composite,
implicit, parallel and self FKs), visibility changes, malformed responses,
scope, bounds and deterministic layout. Display-backed Linux Tk smoke tests
exercise search, graph, ordered pair inspection and table drill-down on
SQLite and PostgreSQL through existing read services. Windows runs controller
tests and checks Tk availability, not native visual QA. Use trusted synthetic
sources only. Real model evaluation #24 remains deferred.
Related #61, parent Studio MVP #9.
