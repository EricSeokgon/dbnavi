# RFC-0009 — Declared-FK relational reads (draft)

Profile: relational-read/0.1-draft. Core Read remains 0.1.0-draft.
Opt in at operator startup (DBNAVI_RELATIONAL_READ=1, default off). The source
advertises query.relational and the profile; existing query.read is unchanged.
The extension accepts a strict structured request, not SQL. See the request schema.

## Contract
One base table and at most one INNER JOIN to a different ordinary table in the
same configured schema. The base is the FK child. The join contains the target,
constraint_id and every ordered from_column/to_column pair. The engine MUST
revalidate the complete declaration and visible object/column metadata in the
read transaction before compiling SQL. No inferred, cross-schema, self, partial
or implicit target-column joins. Scoped constraint IDs are not permanent IDs.
SQLite requires explicit target columns and uses a read snapshot; PostgreSQL
locks both visible tables and checks its catalog. Trusted schemas only.

Explicit columns are projections when no aggregates exist; otherwise every
projected column is a GROUP BY column. At most 16 columns, 8 aggregates, 8 AND
predicates, and 16 FK pairs. Output aliases c1.. and a1.. follow request order.
COUNT(*) or COUNT(column); SUM/AVG/MIN/MAX restricted to supported integer
columns. Projection/group/filter/joins accept only supported integer/text
declarations (PostgreSQL exact approved pg_catalog built-ins). Joins require
matching type families. No raw SQL, wildcard projection, arbitrary expressions,
HAVING, outer joins, multiple joins, typed input, or writes.
Filter values are bounded non-null JSON scalars and bound separately. Limits
are operator/client supplied (1–1000 rows, 1–5000 ms); result budget remains
256 KiB. SQL execution and result ordering use native DB semantics and collation.
For grouped aggregates, a join can change cardinality; the planner must not
claim a business metric is correct solely because its shape is valid.

## Values
PostgreSQL SUM and AVG use native numeric result precision and the canonical
decimal cell, independently of the canonical projection opt-in. AVG reflects
database division/rounding, not an exact rational. SQLite uses native integer
SUM/MIN/MAX and floating AVG, detects non-integer non-NULL dynamic storage
in returned aggregate groups and rejects rather than silently coercing; integer
overflow fails the query. SQL NULL, COUNT and existing int64 representations
remain unchanged. No cross-dialect claim of equal numeric rounding.

## AI and security
When enabled, the existing consent-based local AI planner may propose kind
relational and the exact structured plan; it validates selected metadata and
declared FK pairs before presenting the request for review. The native backend
independently validates again and compiles SQL. No rows are sent to a model.
Only explicit local terminal approval executes once. No automatic retry,
EXPLAIN, results narration or new MCP tool. Local real-model quality is deferred
in #24. No production security or full standard conformance claim.
