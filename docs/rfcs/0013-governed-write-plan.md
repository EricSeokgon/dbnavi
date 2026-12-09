# RFC-0013 — Detached typed update planning (draft)

Profile: governed-write-plan/0.1-draft. Phase 1 of RFC-0002.
Core Read remains 0.1.0-draft. No write privilege is enabled.

## Configuration and scope
An operator explicitly enables change.plan via a local policy JSON file and
stable source UUID (--change-policy and --source-key on call, or a trusted SDK
wrapper). It is not enabled for MCP or ask. Discover the profile and operation
through capabilities; read_only remains true and write_supported remains false.
The operator policy permits only planning, not authorization to apply.
Require exact source-scoped object identity and currently visible metadata.
Policy file <=64 KiB, 1–16 table rules, each with 1–16 distinct allowed update
columns, revision and 30–600 second draft lifetime. Reject duplicate rules,
unknown fields, source mismatches and unsupported identities. Production
planning/writes are not approved by this prototype.

## Request
A strict structured UPDATE proposal with target_id, keys, expected_old,
new_values and max_rows=1. Keys must cover the complete declared PK, including
all composite columns. Explicitly supply one old and one new typed value for
every changed column; keys and PK columns cannot be changed. At most eight
key and eight changed columns. No raw SQL, expressions, arbitrary predicates,
INSERT, DELETE, DDL, implicit defaults or multi-row updates. Supported values:
int64 as canonical signed decimal string (SQLite signed 64-bit INTEGER/INT/
BIGINT/SMALLINT declarations; PostgreSQL smallint/integer/bigint ranges),
text as UTF-8 string <=1024 bytes for exact supported TEXT type, and null
only for a column reported nullable=true, never a key. Reject unsupported
types, NUL, no-op per-column changes, missing/extra old values and out-of-range
integers. PostgreSQL custom/domain types and SQLite dynamic storage require
further adapter-specific verification before apply. Native declaration checks
are not evidence of the current row's value or runtime storage type.

## Draft and digest
Use metadata.context only; never query data rows or execute a mutation.
Recheck exact object identity, current columns, PK positions and dialect.
Return a detached DRAFT containing generated plan_id, source and target,
ordered key fields, sorted changed columns with caller-asserted old and new
values, max_rows=1, policy revision/fingerprint, limited column-metadata
fingerprint, UTC creation and expiry. row_state_verified=false,
approval_required=true, execution_performed=false. The result explicitly
declares persisted=false and write_supported=false.

Fingerprint uses SHA-256 of JSON with recursively sorted object keys,
ASCII escapes, compact separators, no non-finite values; array order is
preserved. For this profile values are strings/integers/booleans/null,
not arbitrary floats. policy_fingerprint hashes the validated policy document;
metadata_fingerprint hashes scoped target, dialect and ordered name/type/
nullable/PK-position metadata only; plan_digest hashes the plan object.
This is the DBNavi draft encoding, not RFC 8785 or a signature. A digest
cannot authenticate a plan or authorize a mutation. The metadata fingerprint
does not cover triggers, cascades, constraints beyond the described PK, physical
object incarnations or concurrent changes. A timestamp is informational until
a later trusted server enforces expiry. No persistent server-side plan store,
preview, approval token, application or status operation exists yet.

## Future invariants (not implemented)
Preview must verify actual keys, row existence, old values, trigger/cascade
and policy scope. Approval must be separately authorized and bind digest,
actor, source, policy/schema state and expiry. Apply must reload and compare
all state within a supported transaction, use a separate write role, durable
idempotency/reconciliation, and fail closed on drift or ambiguous commit.
The detached draft cannot be executed. No row-level authorization or
compliance claim is made. Drafts contain caller-supplied values and should
not be committed to source control or sent to logs or external models.

See [request](../../spec/extensions/governed-write-plan/request.schema.json),
[result](../../spec/extensions/governed-write-plan/result.schema.json),
[policy](../../spec/extensions/governed-write-plan/policy.schema.json).
Related #37 and parent #7. Real model validation remains deferred #24.

## Later extension
RFC-0014 adds a separately enabled digest registry, preview and local decision lifecycle. The plan-only profile remains unchanged and still does not implement mutation or authenticated approval.
