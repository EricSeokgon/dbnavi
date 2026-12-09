# RFC-0023 — Reviewed local AI query assistant (draft)

This increment extends the read-only desktop client using the existing QueryAgent
and LocalChatModel. No new Core Read wire method, model transport, MCP write
capability, source privilege or independent authentication system is introduced.

## Explicit local model configuration and consent

The AI query tab is disabled without a connected supported read source.
The operator specifies the existing literal-loopback chat completions endpoint
and model name, explicitly selects 1–4 visible tables and enters a question
(up to 2000 characters). The row cap is 1–200 and timeout 1–5000 ms.
Every generation or correction requires a new explicit consent to send that
question and selected metadata. Consent resets before the call. Only the
existing bounded local HTTP transport is used. Model configuration, prompts
and proposals are in-memory only, not saved in connection profiles.
Local loopback is not proof of offline inference; verify server forwarding,
logging and model suitability separately. Use synthetic data only.

A metadata-only facade permits capabilities.get, schema.list and
schema.describe, checks current read capabilities and selected object identity,
and filters the visible object list to the selected set. It suppresses optional
business-context/glossary and relational capabilities for this increment.
QueryAgent exports selected column names/types/comments, table comments
and declared relationships within that scope. Descriptions are untrusted and
may themselves contain sensitive information; operator consent covers them.
No host-fetched data rows, credentials, editor contents, old results, backend
exception strings or prior SQL are sent. The question itself can contain
sensitive data. The facade rejects all data operations during planning.

## Propose, review and execute

The existing restricted select/count compiler validates structured output
against current selected metadata and produces a bound query.read request.
No raw model SQL or model tool calls. A clarification is not executable.
The full original question, selected tables, endpoint/model, untrusted model
reason and exact request envelope (including SQL, parameters, limits and
request ID) are displayed as escaped, scrollable, read-only JSON. They are
not proof of semantic accuracy. An operator must compare the request with
the question and explicitly confirm Run reviewed read. The controller stores
a bounded serialized candidate independently of the widget and checks exact
review text and confirmation before consuming it and dispatching it once.
The existing read service remains authoritative; no arbitrary query method
or write path is added. Results use the existing bounded display grid
contract, in a separate AI tab, with row count/elapsed/truncation.
The optional direct-mode audit wrapper still records normal cli read events
without raw SQL/results; GUI review is not a separate audit approval identity.

Changing question, model, selected tables or limits invalidates the proposal.
Refresh discards proposal, selected metadata scope and result; disconnect
drops the session. Only one operation may be active across the workspace.
No persistent chat transcript, automatic execution, hard cancellation or
transfer of a result back to the model. Existing SQL tabs remain independent.

## Explicit correction

Only a dispatched read that returns QUERY_FAILED enables one correction,
with original unchanged settings and fresh selected metadata. Reauthorize
each model call. The model receives the original question, fresh context
and the fixed failure category only, never the raw backend error or old
SQL/parameters/results. An identical request is not offered again.
A distinct new proposal requires another separate execution confirmation.
No correction for denial, timeout, unavailable source/audit or other error.
No automatic retry. The fixed local diagnostic is guidance, not a verified
root cause. Starting a new generation is a new operator action.

## Scope and validation

The first GUI AI panel supports select/count only; existing CLI relational
planning remains unchanged. No GUI relational execution, automatic query
transfer to editor, AI writes, centralized authentication, persistent model
settings or production deployment. Tests use fake models and actual synthetic
SQLite/PostgreSQL read services and Tk display-backed workflows. Windows
controller tests are included, not native visual QA. Model quality and
server privacy/egress remain deferred in #24. Related #67 and parent #9.
