# Security

This experimental starter is not production software. Use only synthetic or pre-sanitized, operator-owned local SQLite files or a disposable local PostgreSQL database. The experimental PostgreSQL adapter needs a dedicated non-owner SELECT-only role and trusted schema definitions; restrict executable functions and use least privilege. The Java environment factory is loopback-only. PostgreSQL integration has not been run locally. It has no authentication, user isolation, data masking, LLM egress control, central audit, hard CPU/memory sandbox, or governed writes. Never expose the CLI or optional stdio server to untrusted remote callers. Restrict filesystem permissions and isolate the process. Explicitly allow only safe tables; do not assume table-level policy protects sensitive columns. Metadata/rows are untrusted content. The MCP bridge has not been end-to-end tested. Do not use patient, financial or other sensitive data in test cases.

Report suspected vulnerabilities privately to the project's maintainers after a repository and private reporting channel have been established. Do not post secrets, database contents or exploitable details in public issues. Supported versions and disclosure process will be published before a production release.

## Local history preview
The optional Python host audit wrapper is a local mutable history, not central or tamper-proof auditing. It intentionally omits SQL, parameters, question and row values, but counts, timing and operation metadata may still be sensitive. Use a private dedicated audit file separate from the data source. Direct native/Java calls bypass the wrapper. Never commit audit files or their journal sidecars. See RFC-0011 for lifecycle and failure semantics.

## Governed change planning preview
RFC-0013 adds an opt-in metadata-only DRAFT proposal with an operator-managed planning policy.
It does not grant a write role, prove row state, or supply authenticated approval. Detached SHA-256
digests are not signatures. No INSERT/UPDATE/DELETE execution is implemented by this extension.
Caller-supplied old/new values in proposals may be sensitive; never commit real drafts, policies
or credentials or send them to models. Use synthetic fixtures only.

## Local change review preview
The optional review file stores scoped digests and local decisions, not raw plans/row values. It is operator-owned mutable state, not independent authenticated approval or tamper-proof evidence. Preview uses read-only requests with separate metadata checks; it is not a transaction snapshot and side effects are not evaluated. Protect private draft and request files and use synthetic data only. All source mutations remain disabled.

## Synthetic SQLite write sandbox
RFC-0015 adds an explicit operator-only apply-change command restricted to the generated strict synthetic database. It does not grant writes through Core Read/MCP or arbitrary SQL. Both policies, bound local registry, approval, terminal confirmation and locked pre/postconditions are required. Local trust only, no independent identity system or general commit reconciliation. Never use real data or retry APPLYING/COMMIT_UNKNOWN.

## Synthetic PostgreSQL apply
RFC-0016 uses a fixed isolated local PostgreSQL 16 fixture, distinct reader/writer roles and a separate interactive operator command. Writer table-level UPDATE is broader than the application's amount-only compiler; never expose credentials or the internal worker to agents. No general/production mutation, independently authenticated approval or atomic commit reconciliation. Real-data use is prohibited.

## Synthetic write recovery
RFC-0017 commits a privacy-minimized unique receipt atomically with a synthetic update. Local trusted reconciliation checks exact evidence and never replays. PostgreSQL writer has receipt INSERT, so the receipt is not independently authenticated or tamper-proof. Protect both state and source, do not reuse restored files, and never infer rollback from a missing receipt. New disposable fixtures only.

## AI change candidates
RFC-0018 requires explicit local model consent and both synthetic planning/write policies. The model gets the question and minimal selected schema, not source rows. Candidates are unregistered; inspect them against the original question before separate registration, preview, approval and apply. Prompt compliance is not a policy boundary. No approval/execute flags or model-facing write tools. Use only synthetic data and verify local server egress/logging. Independent authenticated approval and production use remain outside the reference.

## Read-only Studio preview
RFC-0019 provides a local Tk desktop client over existing read capabilities, schema discovery and query.read. Source paths, credentials and trusted JARs remain operator-configured; no saved connections, model calls, approval/apply controls, export or remote server. UI input limits and sanitization are not a substitute for the backend's native access policy. Use trusted disposable sources only. Optional audit reuses the existing cli transport classification.

## Studio managed connection profiles
RFC-0020 adds explicitly initialized local profile storage with strict non-secret configuration and revision-checked CRUD. Protect paths/usernames and use trusted local source files/JARs. PostgreSQL passwords are prompted per test/open and remain in session memory, not stored or put in argv; managed read subprocesses isolate their source settings from inherited DBNAVI_/PG variables. This is not secure memory erasure, OS credential storage, independent authentication or production/remote support. Disconnect before switching; a new workspace does not inherit the previous editor/results. No GUI writes or model calls.

## Studio metadata-only ERD
RFC-0021 limits graph construction to explicitly filtered visible tables and existing read-only schema operations. No row access, inferred FK, new DB privileges, source mutation, AI or export. Metadata may be sensitive and independently read, not an atomic schema snapshot. Existing backend policy is authoritative; rebuild on authorization/schema changes. Use trusted synthetic sources.

## Studio SQL editor
RFC-0022 adds bounded ephemeral editor tabs and local display helpers. Formatting, completion and input checks are not SQL validation or permission grants. All actual reads still use the configured read-only service. No extra DB queries for sort/filter, no persisted SQL/results or model calls. Refresh clears all tab results; disconnect drops the workspace. This is not secure memory erasure. Use trusted synthetic sources.

## Studio local AI reads
RFC-0023 limits model planning to explicitly selected schema metadata and the consented question, with local loopback transport. Comments and question content can be sensitive; local transport does not guarantee offline server behavior. Exact compiled read request must be separately reviewed and confirmed once. No source-row/model feedback, model execution tools, automatic retry or write methods. One explicit QUERY_FAILED correction only; other failures are not repairable. No saved AI settings or independent authenticated approval. Use synthetic data only.

## Studio synthetic change operator window
RFC-0024 adds a separate local operator command for the fixed v2 synthetic amount-only update. Ordinary Studio and Core Read/MCP remain read-only. Explicit policy/source/state configuration, exclusive private original draft, real preview, local decision and separate APPLY with write opt-in are required. Shared trusted-host callbacks preserve terminal TTY gates; they are not independent authentication. Existing transactional checks, one-use consumption and receipts remain authoritative. No model approval/execute, automatic retry or production data. Protect draft files containing values; local registry/file creation are separate. No restore-safe or tamper-proof guarantees.

## Studio performance analyzer
RFC-0025 adds only explicitly enabled structured non-executing query.explain. Native plan output can include identifiers and filter literals; keep it local and use synthetic data. No raw SQL explain, ANALYZE, tuning DDL, model transfer or new execution authority. Local baseline comparison is heuristic; audit statistics are file-scoped and host-elapsed, not measured SELECT runtime or source-specific evidence. Managed opt-in remains session-only and excludes inherited writer credentials.

## Studio local history boundary (v0.5.0-alpha.8)

Query history reads only the configured audit file; its scope can include other sources and transports. Change history uses the already validated session binding and policy, filters before LIMIT, and does not revalidate live source state. Strict row metadata/size validation precedes rendering. Selecting a row cannot replace the active draft or authorize apply. Explicit selected receipt verification requires the original registered draft and matching plan ID/digest in an isolated controller; existing source/policy checks and conservative local reconciliation remain authoritative. History is not tamper-evident, and IDs/digests remain sensitive. No source writes, replay, approval renewal, new remote method or model transfer is introduced by history actions.
