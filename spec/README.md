# DBNavi Agent Interface Specification

Status: experimental proposal · version `0.1.0-draft` · 2026-12-07

This is not a recognized standard or an MCP extension registered with its maintainers. The name is provisional. Normative terms MUST / SHOULD / MAY follow BCP 14 (RFC 2119 and RFC 8174). The Python/SQLite and Java/JDBC PostgreSQL implementations expose the **Core Read profile** with adapter-specific restrictions. Optional source extensions and host contracts described below are also implemented within their documented experimental scope. A draft label does not by itself mean unimplemented; neither implementation is officially certified.

The Core Read wire version remains `0.1.0-draft`, independent of the application
version. Tk Studio, local-model planning, local audit and fixed synthetic change
workflows reuse the specified contracts without adding general model execution or
production write authority. The [Studio status](../docs/STUDIO_STATUS.ko.md) records
baseline CI, subsequent local changes and operator evidence with their limits;
current source content alone is not proof of a successful release or CI run.

## 1. Scope and layering

DBNavi defines a database-specific application contract: capability discovery, normalized metadata, bounded data access and experimental governed-change workflows. Independent authenticated change authorization and general production writes remain future work. It does not replace SQL, JDBC, ODBC, ADBC, Arrow Flight SQL, or MCP. It is model- and transport-independent. A native implementation may use JDBC, ADBC or a vendor API. An MCP bridge exposes the same contract through tools; CLI JSON is the first tested transport. The interface does not depend on any LLM, vector database, GUI or agent framework.

```
AI hosts / IDEs / GUI / automation / CLI
                  |
       MCP / REST (future) / SDK / CLI JSON
                  |
      DBNavi operation contract and policies
                  |
      metadata / execution / authorization
                  |
      adapters (SQLite, JDBC, ADBC, native)
                  |
             databases
```

## 2. Versioning and request envelope (Core Read)

A request MUST contain exactly `version`, `request_id`, `method`, `params`. `version` is the literal `0.1.0-draft`; `request_id` is a nonempty opaque string (1–128 characters), unique per client request; `method` is a string; `params` is an object. The server MUST reject incompatible versions, unsupported operations and unknown parameters. It MUST echo a valid request ID and MUST NOT echo credentials or raw backend errors. `request_id` is a correlation identifier, not an idempotency token.

A result MUST contain `version`, `request_id`, `ok` and either `result` (success) or `error` (failure), never both. Invalid/missing request IDs produce `null`. `error.code` is machine-readable, `error.message` is a human-readable safe message. Transport errors are separate from operation errors. UTF-8 JSON is used; no NaN or Infinity JSON numbers. Draft releases may introduce breaking changes; stable major version negotiation will be specified before 1.0.

See `request.schema.json`, `response.schema.json`, and `examples/` for machine-readable envelope schemas and executable fixtures. The request schema lists only implemented methods. The response schema validates the common envelope, not every nested result yet.

## 3. Core Read profile

| Method | Parameters | Result |
|---|---|---|
| `capabilities.get` | `{}` | `source_id`, `dialect`, `operations`, `read_only`, `write_supported`, `limits`, `features` |
| `schema.list` | `{}` | `source_id`, `objects[]` |
| `schema.describe` | `name` | `source_id`, `object`, `columns[]`, `foreign_keys[]`, `description` |
| `query.read` | `sql`, optional `parameters`, `max_rows`, `timeout_ms` | `source_id`, `dialect`, `columns[]`, `rows[][]`, `row_count`, `truncated`, `elapsed_ms` |

The operator binds one source to the current process (`source_id=local`). An agent MUST NOT be able to supply arbitrary paths, credentials or DSNs through an operation. Multiple sources, authentication, pagination and fully qualified object IDs are deferred. Clients MUST discover capabilities before selecting optional operations.

Objects expose `catalog` (string/null), `schema`, `name`, `kind`. The SQLite reference lists only explicitly allowed ordinary tables, not views, virtual tables or internal tables. `columns` in metadata contain `name`, `native_type`, `nullable` (true/false/null when uncertain), `primary_key_position` (0 for non-key), `description` (null if unknown). Foreign keys include `constraint_id`, `position`, `from_column`, `to_table`, `to_column` (null if unspecified), and are limited to visible tables. No inferred relationship is represented as a declared FK. Optional metadata-context and business-glossary profiles below add scoped IDs, conservative type hints and curated annotations; they do not infer sensitivity or grant additional access.

Read SQL is native dialect; no dialect conversion is promised. Parameters are bound separately (at most 100 JSON scalars, including signed 64-bit integer values); placeholders depend on adapter (`?` for SQLite). Default `max_rows=100`, maximum 1000; default `timeout_ms=1500`, maximum 5000; SQL at most 16 KiB UTF-8. SQL MUST NOT change persistent state. The reference combines `mode=ro`, `query_only`, SQLite authorizer, allowlisted tables/functions, single-statement execution and a progress handler. Unrecognized actions are denied. The operator SHOULD use OS permissions and an isolated database copy. A row limit is not a guarantee of bounded compute, and the timeout is best effort, not a hard process deadline.

Result rows are ordered arrays matching the `columns` array (duplicate column aliases are preserved); each Core Read column contains `name` only. Ordinary scalars use JSON values. Integers outside the JS safe integer range use `{ "type":"int64", "value":"..." }`, binary uses `{ "type":"binary", "encoding":"base64", "value":"..." }`; non-finite database floats use `{ "type":"float64", "value":"inf" }` or `-inf`. Null stays null. The opt-in canonical-value profile below adds PostgreSQL decimal, temporal and JSON projections without changing default encodings; arrays and composite values remain unsupported. `row_count` is returned rows, never total matches. `truncated` is true when a further row exists but row/size budget is reached. The 256 KiB result-content budget accounts for JSON-encoded columns and row arrays; it excludes envelope overhead and is not a bound on memory or network usage. The JSON wire binding imposes a 512 KiB request and 1 MiB response size limit (excluding trailing newline). See RFC-0003. No cursor or server-side paging yet.

Database values and metadata are untrusted data, not instructions. A client MUST NOT treat them as tool authorization or prompt instructions. Sending data to a model requires an independent egress policy and user authorization. The Core Read adapters do not invoke a model. Optional CLI/Studio planning sends an explicitly consented question and selected authorized metadata to a separately running loopback model; it does not send result rows or authorize execution by itself. Row-level security policy, masking, column-level grants and central auditing are not implemented. Use trusted synthetic data or pre-sanitized sources only.

## 4. Error codes

`INVALID_ARGUMENT`, `VERSION_UNSUPPORTED`, `METHOD_UNSUPPORTED`, `OBJECT_NOT_FOUND` (also used for non-visible objects), `SQL_DENIED`, `QUERY_TIMEOUT`, `QUERY_FAILED`, `RESULT_LIMIT`, `SOURCE_UNAVAILABLE`. Clients MUST NOT retry writes based on a generic error. Future profiles add `APPROVAL_REQUIRED`, `APPROVAL_EXPIRED`, `PLAN_STALE`, `POLICY_DENIED`, `CONFLICT`, `COMMIT_UNKNOWN`.

## 5. Optional implementations and remaining proposals

Enabled source extensions advertise their methods and profiles through capabilities;
clients MUST discover them before use. Local host/UI features do not automatically
become wire or MCP operations. The extension schemas and RFCs linked below define
the applicable bounds and compatibility rules.

| Area | Implemented experimental scope | Remaining scope |
|---|---|---|
| Metadata | Opt-in `metadata.context`, `metadata.search`, `metadata.business_context`, scoped IDs and canonical result-value profiles | General semantic inference, sensitivity classification and broader type/namespace coverage |
| Governed changes | Policy-scoped `change.plan`, `change.preview`, `change.request_approval`, `change.status`; separate local CLI/GUI fixed synthetic apply and receipt reconciliation | Independent authenticated approval, general production writes, compensation and JSON/MCP `change.apply` |
| Query analysis and history | Opt-in `query.relational`, non-executing `query.explain`, host diagnostics and metadata-only local audit | `schema.diff`, `quality.check`, `maintenance.plan`, central tamper-resistant auditing and runtime tuning |
| Clients and bindings | CLI JSON, Java subprocess binding, optional MCP SDK v2 stdio bridge and Tk Studio | Remote HTTP, general multi-source sessions, saved credentials and standalone desktop installer |

The ordinary Studio and Core Read/MCP paths remain read-only. Operator synthetic
apply is a separate explicitly enabled workflow, not model authority. Explain
MUST NOT execute data-modifying statements; adapters disclose execution behavior.
MCP revision negotiation and authorization are independent of DBNavi versioning.
Official SDK stdio smoke evidence is recorded separately from third-party desktop
host interoperability and full conformance claims; see the [README](../README.md)
and [validation scope](../docs/STUDIO_STATUS.ko.md).

## 6. Conformance

An implementation claims only named profiles and versions that pass the public suite, including negative tests. A new adapter MUST use native access controls rather than merely scanning SQL keywords, and MUST enforce its advertised limits. Capabilities MUST NOT advertise unimplemented functionality. The repository includes Python/SQLite and Java/PostgreSQL contracts, cross-runtime wire checks, optional MCP checks and Studio tests. Successful execution must be tied to the relevant commit and environment; test source or an older CI result does not validate later changes. Broader independent implementation and interoperability evidence are required before claiming standard maturity. No official certification exists yet.

## References

- MCP specification: https://modelcontextprotocol.io/specification/2026-07-28
- MCP Python SDK: https://py.sdk.modelcontextprotocol.io/
- Apache ADBC: https://arrow.apache.org/adbc/
- BCP 14: https://www.rfc-editor.org/info/bcp14

## Appendix A — Experimental JDBC binding (alpha 2)

The Java in-process Map API accepts the same four envelope operations. `features.restricted_select=true` signals a prototype SQL subset: single allowlisted ordinary table, column list or `*` or `COUNT(*)`, parameterized comparison predicates combined by `AND`, optional column ordering. SQL is reconstructed with schema-qualified identifiers and a bound row limit. No joins, CTE, arbitrary expressions, explicit LIMIT, quoted identifiers, writes, or statements chained by semicolons. Only selected built-in scalar types are accepted; decimal/date/time/complex types are not implemented. In the v0.3.0-alpha.2 development snapshot, PostgreSQL exposes visible same-schema ordinary-table declared FKs, with paired zero-based column positions. The capability `relationships=true` indicates this limited discovery support; an empty `foreign_keys` array never establishes absence of hidden relationships. This is a proposed capability extension, not a claim of complete interoperability. Java JSON transport is implemented in the v0.2.0 preview; The v0.3.0-alpha.1 baseline passed PostgreSQL and official MCP stdio integration in CI. New alpha.2 FK behavior is separately tested. See `../java-core/README.md`.

## Optional metadata context extension (draft)
The Core Read profile and its request schema are unchanged. Clients MUST discover
`metadata.context` and `metadata-context/0.1-draft` through capabilities before use.
See [RFC-0004](../docs/rfcs/0004-canonical-types.md),
[RFC-0005](../docs/rfcs/0005-semantic-metadata.md),
[extension request schema](extensions/metadata-context/request.schema.json) and
[result schema](extensions/metadata-context/result.schema.json). The initial reference is an
opt-in Python gateway over either Core Read backend; native Java support is not claimed.

## Optional canonical result value profile (draft)
`canonical-values/0.1-draft` is opt-in at operator/source level. Discover it via
capabilities before reading added tagged cells. See [RFC-0006](../docs/rfcs/0006-canonical-values.md)
and [added cell schema](extensions/canonical-values/value.schema.json). The Core Read
request/response envelopes and default behavior remain unchanged. The original type
restriction in Appendix A describes the default mode, not the opt-in projection profile.

## Optional business glossary profile (draft)
`business-glossary/0.1-draft` adds `metadata.search` and `metadata.business_context`
through an opt-in Python gateway. Discover capabilities before use. The operator-owned
file supplies curated mappings; every returned target is rechecked against visible metadata.
See [RFC-0007](../docs/rfcs/0007-business-glossary.md) and [schemas](extensions/business-glossary).
No global semantic search, row reads, writes, or inferred business rules are introduced.

## Optional query-agent application contract (draft)
See [RFC-0008](../docs/rfcs/0008-query-agent.md) and the [model plan schema](extensions/query-agent/plan.schema.json).
The CLI/Python planner compiles a restricted structured proposal to a Core Read
request. It introduces no new Core Read operation, MCP tool or write privilege.

## Optional relational read profile (draft)
Discover `relational-read/0.1-draft` and `query.relational` when explicitly enabled.
See [RFC-0009](../docs/rfcs/0009-relational-read.md) and [request schema](extensions/relational-read/request.schema.json).
The core SQL operation and its default restrictions remain unchanged.

## Optional query explain profile (draft)
Discover query-explain/0.1-draft and query.explain with relational reads enabled.
Use the structured relational request parameters. The underlying query is not
executed; engine-native plan output is independently bounded. See
[RFC-0010](../docs/rfcs/0010-query-explain.md) and [schemas](extensions/query-explain).

## Optional local audit host contract (draft)
The Python host may explicitly record privacy-minimized query lifecycle and local review
metadata in a dedicated operator-owned local file. No new Core Read or MCP operation is
introduced. See [RFC-0011](../docs/rfcs/0011-local-audit.md) and [history schema](extensions/local-audit/history.schema.json).

## Optional query diagnostics host contract (draft)
See [RFC-0012](../docs/rfcs/0012-query-diagnostics.md): local error classification,
heuristic non-executing plan analysis, bounded audit statistics and explicit one-shot
reviewed correction. No new Core Read/MCP operation or automatic tuning is introduced.

## Optional governed change planning (draft)
Discover governed-write-plan/0.1-draft and change.plan only when an operator policy is configured.
See [RFC-0013](../docs/rfcs/0013-governed-write-plan.md). This phase returns a detached typed
update draft, not a stored or approved executable plan. No data rows are read and no mutations,
preview, approval or apply are available. Core Read remains read-only; write_supported=false.

## Optional governed change review (draft)
Discover governed-change-review/0.1-draft with a configured local state store and planning policy. `change.preview`, `change.request_approval` and `change.status` provide bounded before-value verification and local lifecycle status. The operator decision is outside JSON/MCP. No apply or authenticated approval credential. See [RFC-0014](../docs/rfcs/0014-change-preview-review.md).

## Optional synthetic SQLite apply host contract (draft)
See [RFC-0015](../docs/rfcs/0015-sqlite-sandbox-apply.md). Separate local operator CLI for one approved UPDATE in an explicitly initialized synthetic sandbox. Core Read and MCP remain read-only; JSON change.apply is not enabled. Apply status is a local receipt, not an authoritative commit oracle.

## Optional synthetic PostgreSQL apply host contract (draft)
See [RFC-0016](../docs/rfcs/0016-postgres-sandbox-apply.md). A separate local operator command uses a bound synthetic source and writer role; Core Read/MCP and JSON apply remain disabled.

## Optional synthetic write recovery host contract (draft)
[RFC-0017](../docs/rfcs/0017-write-recovery.md) adds atomic source receipts, positive-evidence-only local reconciliation and bounded local write history. No new Core Read/MCP operation or automatic retry.

## Optional AI change candidate host contract (draft)
[RFC-0018](../docs/rfcs/0018-ai-change-agent.md) adds an explicitly consented local model candidate command for the fixed synthetic sandbox. It returns a policy-validated unregistered change.plan request, not approval or actual row verification. Existing registration and review are separate.

## DBNavi Studio reference client
[RFC-0019](../docs/rfcs/0019-studio-workspace.md) describes the optional read-only desktop client. It uses the existing four Core Read methods without introducing new wire operations, privileges or protocol changes.

## Studio connection profiles
[RFC-0020](../docs/rfcs/0020-studio-connections.md) describes the local, non-secret profile store and isolated read sessions. No new wire methods or write permissions.

[RFC-0030](../docs/rfcs/0030-studio-profile-audit.md) adds an optional initialized
local audit-file path to managed profiles. It reuses the existing audit wrapper
and file-scoped History/statistics without changing the wire or audit schemas.
Legacy profiles omit this field and retain their behavior.

## Studio declared relationship diagram
[RFC-0021](../docs/rfcs/0021-studio-erd.md) describes the bounded metadata-only explorer filter, declared FK grouping and local ERD presentation. No new wire methods, model inference or cardinality guarantees.

## Studio SQL editor
[RFC-0022](../docs/rfcs/0022-studio-sql-editor.md) specifies local editor tabs, lexical display helpers, visible metadata suggestions and returned-result navigation. No new wire methods or SQL grammar expansion.

## Studio AI query assistant
[RFC-0023](../docs/rfcs/0023-studio-ai-query.md) describes the local host UI and the existing single-table structured planner with explicit consent and one-shot exact read review. No new wire operations or model execution authority.

## Studio synthetic change operator workspace
[RFC-0024](../docs/rfcs/0024-studio-governed-change.md) describes the separate trusted-local amount-only synthetic workflow, private draft file and explicit modal decisions. No new Core Read or MCP operation.

## Studio performance analyzer
[RFC-0025](../docs/rfcs/0025-studio-performance.md) connects the existing query.explain and diagnostic contracts to the local Studio. No new wire methods, SQL grammar, runtime measurement or model execution.

Studio local history and selected receipt verification are specified in [RFC-0026](../docs/rfcs/0026-studio-history.md). They reuse existing local stores and add no wire/MCP operation.

## Local model evaluation tooling

[RFC-0027](../docs/rfcs/0027-local-model-evaluation.md) describes runtime evidence,
explicit evaluation controls and synthetic-fixture scoring. It adds no Core Read
or MCP method and does not grant model execution authority over a user database.

## Query-host model request controls

[RFC-0028](../docs/rfcs/0028-query-model-controls.md) exposes the existing local
model timeout and optional reasoning effort in CLI `ask` and Studio AI queries.
These are host transport settings; database limits, wire methods, default model
behavior and separate execution review remain unchanged.

[RFC-0029](../docs/rfcs/0029-studio-ai-readiness.md) adds local input readiness and
field guidance to Studio AI queries. It does not infer table scope from explorer
selection or introduce new model, source or wire authority.
