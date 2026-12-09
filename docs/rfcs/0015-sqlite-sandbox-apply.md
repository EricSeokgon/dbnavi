# RFC-0015 — Local SQLite sandbox apply (draft)

This first transactional write reference is deliberately limited to the synthetic
database created exclusively by `init-write-demo`. It is not a general production
SQLite write adapter. Core Read and MCP remain read-only, and JSON change.apply
is still unsupported. No actual user database should be used.

## Binding and authority
A separate operator-selected write policy (sqlite-local-apply/0.1-draft) is
required in addition to the planning policy, source UUID and local review store.
The source has the fixed application ID and exact strict write_items schema,
including its automatic unique index. Any extra schema object is denied.
The version-2 review store registers a file-identity digest (resolved path,
device and inode), write-policy digest and plan ID atomically with the draft.
Bound plans require the same binding for preview, review, status and apply;
old unbound plans cannot be promoted to write plans. Version-1 stores remain
usable for read-only review; create a new v2 store for sandbox apply.
Trusted local paths/files and OS permissions are prerequisites. File identity
is not a cryptographic attestation; copied/restored state, hostile filesystem
changes and independent authenticated approvers are outside the prototype.

## Execution
Separate local `apply-change` requires an interactive terminal,
--enable-sandbox-write, original registered APPROVED draft, matching policies
and file binding, and exact APPLY input after displaying the draft. No model,
remote API, approval token or write privilege is added to Core Read. Only
UPDATE of label/amount by complete id PK on write_items is allowed. Before
source dispatch, commit a unique attempt in the separate state DB with
READY -> APPLYING. Never reuse a consumed plan, even after known rollback.

Open the exact existing sandbox read/write with trusted_schema off, foreign
keys on, DELETE journal and FULL synchronous. BEGIN IMMEDIATE serializes
writers. Validate file identity, exact schema, current column fingerprint,
scope, expiry, actual typed key and expected old values inside the transaction.
Compile fixed UPDATE OR ABORT with bound values. Authorizer denies unrelated
reads, updates and other actions during the mutation; no triggers or extra
schema features are accepted. Require one affected row and exact postcondition
including unchanged columns. Check expiry and identity again before commit.
Rollback on failure before commit. Constraint failure is a normal rollback.
No multi-row, INSERT, DELETE, DDL, arbitrary SQL, or PostgreSQL writes.

## Outcome and replay
The state store records attempt ID, start/end, fixed code and APPLYING/APPLIED/
ROLLED_BACK/COMMIT_UNKNOWN separately from review state. A process crash or
receipt failure can leave APPLYING; treat as potentially committed, do not
retry. A failed commit acknowledgment is COMMIT_UNKNOWN. State and source
commits are not one atomic transaction. Known rollback also consumes the
plan; create and review a new plan if appropriate. No automatic reconciliation,
restore-safe replay protection or universal undo. apply-status inspects the
local registry; it is not a general database commit oracle. An approved
review is not independent authentication. Real model evaluation remains #24.

Successful apply responses return the exact start/end timestamps from the durable registry. Cancellation leaves READY (a fresh interactive attempt may be requested); retry_permitted=false prohibits automated retry. Status lookup requires the original bound local source and policies in this preview.

## Later extension
[RFC-0017](0017-write-recovery.md) supersedes the v1 synthetic fixture with v2 atomic source receipts and explicit reconciliation. Use new disposable fixtures; no automatic migration of v1 sources or approvals is supported.
