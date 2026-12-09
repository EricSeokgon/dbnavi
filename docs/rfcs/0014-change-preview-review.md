# RFC-0014 — Verified change preview and local review lifecycle (draft)

Profile: governed-change-review/0.1-draft. Phases 2–3 local preview of RFC-0002.
Core Read stays 0.1.0-draft. No mutation or apply capability.

## Operator boundary and state store
Explicitly initialize a dedicated private SQLite state file with
`dbnavi init-change-store --change-state-db PATH`. Configure --change-policy,
--source-key and --change-state-db on call. The CLI refuses source/audit DB
aliasing. The full change.plan result remains detached (persisted=false).
The optional wrapper registers its generated plan_id, source UUID, exact
digest, policy and column-metadata fingerprints, creation/expiry and lifecycle
state before returning it. No full plan, PK values, before/after values,
raw SQL, model data or credentials are stored. No import of old detached drafts:
regenerate under the configured store. Keep the returned draft private.
A hash is not a signature. The trusted local store binds the original
issued digest; recomputed altered plans cannot match that record.
Use private directories; local OS/file access is the trust boundary,
not a remote authentication or independent identity/role system.

## Operations
- change.preview accepts {"draft": the original change.plan result}. Require
  DRAFT and the registered digest. Revalidate current policy/metadata and
  exact complete PK, use the existing read-only backend to SELECT key and
  changed columns with bound key values (limit two output rows, 5000 ms).
  Exactly one complete untruncated row must match exact typed keys and old
  values (including null and int64 strings); no coercion. Recheck current
  metadata after the read. On success return PREVIEWED with actual before
  and proposed after values. On a missing/ambiguous/mismatched row or stale
  metadata/policy return STALE without exposing mismatching row values.
  Unexpected backend errors do not advance the state.
- change.request_approval accepts plan_id and plan_digest. Only PREVIEWED
  transitions to APPROVAL_PENDING. It grants no approval or token.
- change.status accepts the same reference and returns scoped lifecycle
  status and historical verification/decision timestamps, no row values.
  row_state_verified is true only when this response contains a fresh
  successful preview. last_verified_at is historical, not proof of current state.
- review-change is a separate local interactive CLI (or trusted SDK)
  accepting the original successful plan response file. Require pending state
  and exact registered digest. Reverify current data, show the draft/actual
  before/after and require APPROVE or REJECT; other input cancels. Recheck
  row state again after APPROVE, before recording the decision. The store
  uses BEGIN IMMEDIATE and a state-conditional UPDATE, refusing terminal-state
  replacement. No JSON/MCP approval or apply operation is exposed.

## State and limitations
DRAFT -> PREVIEWED -> APPROVAL_PENDING -> APPROVED or REJECTED.
Active states expire at the recorded expiry; observed policy changes or
failed row/metadata checks invalidate the relevant state. Expiry and policy
changes are materialized when status/transition is requested. Source UUIDs
must uniquely identify the configured logical source; source authenticity,
same-name object recreation and policy file administration remain operator
responsibilities. The store is mutable by its OS owner, not tamper-evident.
The state file has a 64 MiB main DB page cap for new writes, not a hard quota.
A review is a local decision, not an authenticated approver credential.
The underlying source is always read-only. Preview metadata checks and row
reads are separate operations, not a locked atomic snapshot. Data can change
after verification. Direct row count is not a trigger/cascade impact estimate:
side_effects_verified=false. Before any future apply, implement independent
authenticated approval, expiry/revocation, transactional revalidation, trigger/
cascade policies, durable idempotency, audit and ambiguous-commit recovery.
Never use production or sensitive data in this prototype.

See [request schema](../../spec/extensions/governed-change-review/request.schema.json)
and [result schema](../../spec/extensions/governed-change-review/result.schema.json).
Related #40, parent #7. Real model evaluation remains deferred in #24.
