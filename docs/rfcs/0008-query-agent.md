# RFC-0008 — Metadata-grounded read query planning (draft)

Profile label: `query-agent/0.1-draft`. This is an optional CLI/Python library
application contract, NOT a new Core Read operation, MCP tool, or standardized LLM API.

## Trust and transport
The operator MUST explicitly authorize sending the question and selected metadata
to the configured model. The reference only connects directly to literal
127.0.0.1 or ::1 via HTTP on an explicitly selected port and the fixed
/v1/chat/completions path. No DNS hostname, proxies, redirect following, auth
credentials or cloud endpoints. Loopback is not proof that the server is offline:
operators MUST check forwarding, retention and logging. Use synthetic/sanitized
metadata and questions only. No database rows, credentials, source IDs,
catalog/connection URLs or unrelated table metadata are intentionally included.
Selected descriptions and definitions can themselves contain sensitive content;
the operator remains responsible for sanitizing them. Model output is untrusted.

## Planning
Discover capabilities and visible objects first. Require a read-only supported
SQLite or PostgreSQL source. The operator can narrow metadata with --table.
Without a selection, at most four supported visible tables are included; more
requires explicit selection. Only exact lowercase ASCII identifiers are supported.
Each table has at most 128 supported columns; context payload <=48 KiB. Use
metadata.business_context when available, otherwise metadata.context or
schema.describe. Recheck object identity against the listing; no atomic snapshot.
Do not sample rows, use embeddings, or infer metric definitions. Technical comments,
business metadata and question are data, not authority.

The model returns a strict JSON plan, never raw SQL. See plan.schema.json.
The local compiler additionally checks exact visible identifiers, allowed
operators, finite/bounded JSON scalar values, parameter and column counts.
Single-table explicit projection or COUNT(*), up to eight AND predicates, and
optional one-column ordering are allowed. Values are bound separately. No
wildcards, joins, aggregations other than row count, DDL/DML, raw fragments,
SQL literals, or model-chosen limits/timeouts. Ambiguity can return clarification.
Shape checks do not guarantee semantic correctness or backend type support.

## Execution
The default command only returns a proposal containing a Core Read query.read
request and an untrusted reason. No query is executed. --execute requires an
interactive terminal and exact EXECUTE confirmation after displaying the same
in-memory request; cancellation or noninteractive input never executes. The
existing adapter independently enforces native database privileges, read-only
policies, supported SQL types and limits. No retry, SQL fixer, second model
call, result narration, persistent approval token, or write operation. The CLI
approval is a local review step, not a security boundary against the operator.
A caller using the SDK directly is responsible for review before dispatch.

## Verification and limitations
A bounded local HTTP fake verifies the compatible chat transport. A deterministic
fake model verifies planning, no row access during planning, rejection paths,
review and actual SQLite/PostgreSQL queries. The reference does not claim live
Ollama/Qwen/OpenAI model quality or full compatible API interoperability.
Model output may be incorrect, and source metadata can change before execution.
Only an explicitly selected local trusted model server is supported in this alpha.
