# RFC-0002: Governed changes
Status: Draft / partial read-only reference. [RFC-0013](0013-governed-write-plan.md) defines detached planning; [RFC-0014](0014-change-preview-review.md) adds registered digests, verified row preview and local review states. [RFC-0015](0015-sqlite-sandbox-apply.md) adds a separately opted-in local synthetic SQLite single-row update path. Independent authenticated approval, general apply API, authoritative commit reconciliation and production mutations remain NOT IMPLEMENTED.

## Contract proposal
The agent may propose a typed change but may not authorize itself. The operator's policy and database grants remain authoritative. Arbitrary write SQL is not part of the first Write profile. Begin with primary-key scoped updates with explicit old-value preconditions, bounded row counts and no DDL. Future insert/delete and migration profiles require separate capabilities.

1. `change.plan`: input source/object identity, intended operation, explicit predicate or stable keys, typed new values, expected old values, schema revision and expected row cap. The server resolves policy and creates a canonical immutable plan, `plan_id`, digest and expiry. No mutation.
2. `change.preview`: show exact approved scope, redacted before/after values, affected keys/count and known triggers/cascade limitations. The server must not misrepresent estimates as exact or promise rollback for nontransactional operations.
3. `change.request_approval`: ask an independent authenticated human or separately authorized policy service for approval; agent cannot generate or approve the credential. Approval binds approver, requesting actor, source, plan digest, scope, expiry and policy revision. Use unpredictable one-time approval ID; keep it on server; no agent-controlled boolean.
4. `change.apply`: authenticated actor requests execution with plan reference and idempotency key. Server checks approval, current permissions, expiry, nonce, schema and before-state under an adapter-specific transaction/locking strategy, then performs the exact approved operation. Any mismatch → abort (`PLAN_STALE`/`POLICY_DENIED`); never auto-expand scope. Confirm affected rows, commit, and record outcome.
5. `change.status`: report authoritative status for idempotency key; never blindly retry an ambiguous commit. Durably record audit and replay protection. When commit cannot be reconciled, return `COMMIT_UNKNOWN` and require reconciliation before retry.

## State model
`DRAFT → PREVIEWED → APPROVAL_PENDING → APPROVED → APPLYING → APPLIED`

Terminal/non-success outcomes: `REJECTED`, `EXPIRED`, `STALE`, `FAILED`, `COMMIT_UNKNOWN`. `COMMIT_UNKNOWN` can transition only through trusted reconciliation. Concurrency and approval revocation are checked at apply. Approvals cannot be reused across sources or plans. Exact idempotent replay returns the original outcome, not a second mutation; reuse with different digest is rejected.

## Safety invariants
- Separate read and write DB roles; no write privilege for read tools. Human approval is additional, not a substitute for authorization.
- Policy enforces object, column, row, action, actor and environment scopes and rejects unsupported transactional semantics. Production writes default denied.
- Only approved typed values and stable keys are executed using bound parameters. For preview/application drift, compare locked rows and old values, not only affected count.
- Triggers/cascades and external side effects may escape direct row previews; block when semantics cannot be evaluated or separately authorized.
- An audit record contains actor, source, plan digest, decision, result, timestamp and correlation/idempotency IDs, with sensitive data redacted. Plan digest does not replace authentication or secure storage.
- Define durable transaction/audit reconciliation, cancellation, and recovery per adapter. No universal undo guarantee.

## Required negative tests
Forged approval; altered plan; wrong actor/source; expired/revoked approval; replays; stale schema/rows; extra rows; changed permissions; conflicting updates; transaction failure; lost commit acknowledgement; trigger/cascade scope; sensitive audit data exposure.

The optional [RFC-0016](0016-postgres-sandbox-apply.md) adds the separate synthetic PostgreSQL 16 amount-only write reference. Production and general apply remain unsupported.

[RFC-0017](0017-write-recovery.md) adds atomic synthetic source receipts and positive-evidence-only local reconciliation. It does not provide independent authenticated approval, general apply, restore-safe recovery or automatic compensation.

[RFC-0018](0018-ai-change-agent.md) adds a separate metadata-only AI candidate command for the synthetic sandbox. Model output is never an approval or automatically registered/executed; independent authentication and production apply remain unimplemented.
