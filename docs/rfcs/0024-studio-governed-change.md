# RFC-0024 — Dedicated local synthetic change operator workspace (draft)

This increment connects the existing RFC-0013–0018 synthetic change workflow
to a dedicated local Tk window. It is separate from the normal read-only
Studio, managed connection profiles, AI query panel and MCP. No new wire
operation or write privilege is introduced. Core Read remains 0.1.0-draft.

## Source configuration and scope
Launch studio-change with explicitly configured synthetic source, source UUID,
planning policy, write policy and initialized v2 local review store. Only the
fixed v2 SQLite or loopback PostgreSQL fixture is accepted, with its existing
source/role/identity checks. This GUI restricts both engines to a single
write_items.amount UPDATE with a complete id PK and explicit typed int64
old/new values. It does not extend existing CLI support or grant a new role.
By default the GUI can plan and review but cannot apply. The separate
--enable-sandbox-write flag must be present to allow the final apply path.
Normal studio has no such flag. No managed connection/credential persistence
or switching in the operator window.

## Candidate and private draft
Manual entry validates a detached candidate through ChangePlanService. The
optional AI action calls the existing ChangeAgent after per-call consent for
the question and metadata; it uses the fixed policy-scoped context, not actual
rows. Only amount candidates are accepted by this GUI, even if the underlying
SQLite write policy allows label. Clarification is not executable. Model
output and the original question require direct operator review. No automatic
registration, approval, apply, retry or model feedback.
The operator reviews the exact typed candidate and explicitly selects REGISTER
and a new private JSON draft path. Revalidate policy/source/metadata and
compare the static plan fields before and after registration. Use exclusive
creation (POSIX mode 0600; Windows inherits directory ACLs), never overwrite.
Save the original successful change.plan response and fsync the file. Source
rows are not read or mutated at registration. Registry and file creation are
separate; a file failure can leave an unused DRAFT registry entry. No mutation
is allowed without the saved original draft. Opening an existing draft checks
the registered digest, source and policy binding; a recomputed digest is not
enough. Check the exact saved content before operations and after decisions.
Draft files contain caller-supplied row keys and values: use private trusted
directories, never commit real values, no automatic transcript or result export.
Do not use operating data in this alpha.

## Preview, approval and execution
The existing change.preview, change.request_approval and change.status methods
remain authoritative. Display the actual verified before value, proposed after
value and direct matched-row count (one). A later status without a fresh
preview is historical only. Snapshot consistency, trigger/cascade impact and
independent authenticated approval are not claimed.
Refactor terminal review/apply to delegate to a shared trusted local host
decision callback. Terminal wrappers retain their TTY requirement. The GUI
uses a separate scrollable read-only modal displaying exact JSON supplied by
the engine; explicit APPROVE/REJECT/CANCEL records the local decision only.
The engine rechecks current metadata and actual values before approval.
The final APPLY modal is separate and available only for an approved READY
plan and explicit write opt-in. Existing source lock, schema/old/new checks,
expiry, durable one-use reservation, transactional UPDATE plus unique source
receipt, rollback and uncertain commit semantics are unchanged. Cancellation
does not dispatch a mutation. UI worker does not access Tk; decision requests
are sent to the event thread, which returns the chosen button value. No source
write lock is held while waiting for a human decision. There is no fake TTY
or approval via model, JSON, remote API or MCP.
All callbacks are trusted local host functions, not authentication credentials.
A caller with OS access or writer credentials remains inside the trust boundary.

## Status and recovery
The GUI reads the existing review and apply statuses and shows the last action
receipt separately from the immutable draft. A cancelled action can be
refreshed to READY. An unresolved APPLYING/COMMIT_UNKNOWN must not be retried.
Explicit Check commit receipt uses existing positive-evidence-only recovery;
missing/mismatched evidence is not proof of rollback. Save the draft and keep
the configured state DB to inspect the result after restart. The UI does not
automatically purge, undo, restore or retry anything. No raw values are added
to the source receipt or local registry; the explicit private draft is the
only new durable copy of the plan values.

## Verification
Controller tests use actual SQLite, fake model, tamper/expiry/drift/constraint/
receipt cases. Linux display-backed tests exercise real modal buttons and
actual synthetic SQLite and PostgreSQL. Windows controller checks remain;
native Windows GUI appearance and packaging are not yet verified.
Independent authenticated approval, compensation, generic/production writes,
restore-safe recovery and actual Ollama/Qwen quality (#24) are still separate.
Related #70, parent Studio #9 and governed write #7.
