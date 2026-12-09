# RFC-0017 — Atomic source receipts and conservative write recovery (draft)

This local synthetic-only increment extends RFC-0015/0016. Core Read and MCP
remain read-only; there is no remote write or recovery operation.

## Source transaction evidence
The new synthetic fixtures contain a fixed dbnavi_write_receipts table:
plan_id (primary key), attempt_id (unique), plan_digest, source_binding,
write_policy_fingerprint. No row keys, old/new values, SQL, credentials or
model prompts are stored. Digests and identifiers can themselves be sensitive.
Use private fixtures only. These are not signatures or independent authentication.
The existing source transaction, after verifying one exact UPDATE and all
postconditions, MUST INSERT its unique receipt before COMMIT. Failure to insert
(including a duplicate plan or attempt) MUST abort the source update. SQLite
authorizer permits only the fixed receipt insertion in addition to its bounded
UPDATE; PostgreSQL grants writer SELECT/INSERT on the receipt table, no
UPDATE/DELETE/TRUNCATE, and reader SELECT only. Exact schema/constraint/index,
source marker/identity and role checks apply. PostgreSQL locks the receipt
relation in ROW EXCLUSIVE for write; the business table retains its restrictive
SHARE ROW EXCLUSIVE lock. SQLite uses a version-2 fixture and BEGIN IMMEDIATE.
PostgreSQL uses a v2 marker and receipt table OID in its source binding.
Older sandbox files/schemas are NOT migrated; recreate disposable fixtures and
generate new drafts/approvals. Use the pinned old version to inspect old
registry records; no automatic recovery of v1 source commits is offered.

## Reconciliation
An operator invokes reconcile-change with the original registered draft,
source and policies, without writer credentials on the PostgreSQL evidence
path. Read by plan_id OR attempt_id, limit 2, compare all five fields.
Return MATCHED, ABSENT, MISMATCH (or CONFLICT if a locally rolled-back attempt
has matching evidence), NOT_ATTEMPTED. No raw receipt values are returned.
Only a matching committed receipt allows local APPLYING/COMMIT_UNKNOWN to
become APPLIED, with RECONCILED_COMMIT and local reconciliation time as
finished_at. The operation is idempotent and does not execute any source UPDATE.
An expired approval may have a historically committed attempt; reconciliation
does not renew approval or grant future writes. Missing receipt is NOT proof
of rollback (worker may still be running, storage may be unavailable, or
history may be lost). Never infer commit from current business row values.
No evidence, mismatch, unavailable source or contradictory rollback record
must not trigger re-execution. APPLIED/ROLLED_BACK records are not overwritten.
The already consumed plan remains non-retryable; compensation/undo requires
a separately designed and approved new change.

## History and limits
write-history reads up to 100 bound plan records in the trusted local v2
registry without source connection, ordered by creation time. Return stored
approval/attempt states, IDs, digest and local timestamps only; not live
verification, tamper-evident audit or all-time source history. No automatic
purge. Source receipt accumulation is unbounded in this disposable fixture.
Source and local registry commits are separate, but the source business
UPDATE and receipt are one transaction. Only positive receipt evidence
is reconciled; no guarantee across restores, malicious filesystem/admin
changes, or forged receipts by someone holding writer credentials.
Local trusted operator boundary only, not independent authenticated approval.
Recovery of missing local registration, compensation plans and centralized
audit remain future work. Actual model validation #24 stays deferred.

See [recovery result schema](../../spec/extensions/write-recovery/result.schema.json)
and [history schema](../../spec/extensions/write-recovery/history.schema.json).
Related #49 and parent #7.
