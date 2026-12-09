# RFC-0018 — AI-assisted synthetic change proposals (draft)

Profile: ai-change-agent/0.1-draft. This is a local host contract, not a
new Core Read or MCP operation. It connects a local model's structured
candidate to existing governed change planning without granting write authority.

## Explicit source and metadata consent
The operator selects a trusted local model endpoint, source UUID, separate
planning and sandbox write policy files and the existing read configuration.
The command requires --allow-metadata-to-model, covering the question as
well as metadata. Only the fixed version-2 synthetic SQLite or PostgreSQL
sandbox is supported; production use is prohibited. No writer credentials
are required during proposal generation. The existing LocalChatModel supports
only literal loopback endpoints and bounded JSON. Loopback does not prove the
server does not forward or log data. The operator must verify that separately.

Validate the source binding, read-only capabilities, exact target identity
and metadata. Include only the fixed table name, declared PK, supported typed
value forms, max_rows=1 and columns in the intersection of the two policies.
Do not send row samples, database values fetched by the host, credentials,
source UUIDs, file paths, policy fingerprints, unrelated columns, comments
or glossary descriptions to the model. The question itself may contain
values or sensitive information; use synthetic input only.

## Model output and host validation
The model may return exactly {"kind":"clarify"} or an update candidate with
kind, keys, expected_old and new_values. The prompt instructs it to use
explicitly supplied values and clarify missing or ambiguous requests.
Prompt compliance and semantic correctness are NOT guaranteed. The host
rejects unknown fields, non-update kinds, unsupported types/identifiers,
non-PK targets, mismatched old/new columns, unauthorized columns, out-of-range
values and no-op changes. The host constructs the exact source-scoped
change.plan request with the fixed operation and row cap, calls the existing
metadata-only ChangePlanService for validation, compares current metadata
fingerprint and rechecks the source binding. It returns the request, not
the temporary detached draft used for validation. No row state is verified.

## Separate registration and approval
The candidate response explicitly sets registered, approval_granted,
row_state_verified and execution_performed to false. No local review state
is accessed or written by this command. The operator must review the
candidate against the original question, then explicitly submit the request
to call with the original source, policies and initialized review store.
That creates a fresh registered DRAFT and checks current policy/metadata.
Candidate generation and later registration are not an atomic snapshot or
a cryptographically bound source handoff. Do not reuse source UUIDs.

Existing change.preview reads actual values and rejects stale candidates.
change.request_approval only requests review. review-change and apply-change
require separate terminal decisions. There is no execute/approve flag,
write SQL, tool calling, repair/retry loop or automatic registration in
propose-change. No model receives the preview result or the execution receipt.
The existing local approval is not independently authenticated.
Apply remains synthetic-only and uses the existing receipt/transaction logic.

## Verification and limits
Fake-model tests verify metadata-only access, policy intersection, rejection,
separate registration and real synthetic SQLite/PostgreSQL update and receipt
after explicit review. They do not measure natural-language model accuracy.
Actual Ollama/Qwen evaluation remains deferred in #24.
Independent authenticated approval, compensation plans, general production
writes and restore-safe reconciliation remain open in parent #7 or follow-up
issues. The SDK trusts its local operator to configure consistent source and
model objects. See [result schema](../../spec/extensions/ai-change-agent/result.schema.json).
Related #52.
