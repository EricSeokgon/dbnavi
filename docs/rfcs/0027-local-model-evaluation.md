# RFC-0027 — Reproducible local model evaluation

Status: experimental host tooling · 2026-12-09 · tracking issue #24

## Purpose and scope

Fake-model conformance tests prove software behavior, not model accuracy. Add an
operator-run harness for an actual local Ollama model, starting with the existing
single-table SQLite query-agent profile. This tooling does not change a Core Read
operation, planner grammar, ordinary CLI execution approval, or Studio behavior.

PostgreSQL real-model evaluation, relational reads, independent forwarding/logging
policy verification, and broader model-quality conclusions remain outside this
first stage. Issue #24 stays open until its actual evidence requirements are met.

## Runtime evidence

The preflight accepts the same explicit literal loopback endpoint as the model
transport. It reads the server version, exact installed tag/digest/quantization,
selected model configuration and running-model placement. Only `--load-model`
sends an empty native chat request, with `num_ctx=4096`. It never downloads a model,
changes Ollama settings, stops another model, or opens a database.

Do not equate distribution size with runtime VRAM. Retain observed `size_vram`,
context length and runner digest separately from the installed tag digest; a
manifest-list digest may differ from the chosen runner digest. Hardware collection
contains CPU/GPU names, driver version and memory quantities, not account names,
process lists, hostnames, credentials or local model paths.

Reject models advertised as remote before inference. Loopback and local tag
metadata do not independently prove no forwarding. The optional experimental
`/api/status` endpoint can record the server's declared cloud policy; unsupported
or invalid responses leave it unknown. Retention and logging are separate checks.

Use the live `/api/show` thinking descriptor. For the OpenAI-compatible API,
`reasoning_effort=none` maps to native boolean false; a named `off` is appropriate
only if explicitly supported by the selected model. Unsupported names can fall
back to the model default. Never infer an effective mode merely from HTTP 200.

## Transport compatibility

`LocalChatModel.complete` continues returning the decoded plan. Existing defaults
remain a 20-second timeout, temperature 0 and 1024 output tokens. Explicit SDK
evaluation overrides permit a 1–600 second timeout, 128–8192 output tokens and a
bounded reasoning-effort name. Omitted reasoning effort is not sent.

The transport remains literal-loopback-only, directly connected without proxy
inheritance or redirects, and bounded in bytes. Exactly one complete assistant
choice with strict JSON is required. It never removes thinking tags or Markdown,
repairs JSON, or permits tool/function output. A larger evaluation timeout does
not change the database query timeout or production-facing defaults.

`last_call_metrics` is replaced before each serial call and includes monotonic
elapsed milliseconds, HTTP status, returned model, finish reason, optional usage
counts and a fixed error code. Missing or malformed counts are null. No count is
estimated. No prompt, response text, reasoning text or backend error is placed in
these metrics. The harness separately records the synthetic prompt and parsed
plan needed to reproduce an attempt.

## Fixture execution and scoring

The harness constructs its own deterministic disposable SQLite database and does
not accept a user database path, credentials, SQL file, or live connection profile.
Both explicit metadata-to-model consent and fixture-read consent are required.
It uses QueryAgent for proposals and the existing readonly Service for execution
of supported fixture cases. It does not forge a TTY or bypass ordinary CLI review.

The fixed Korean/English cases cover projections, predicates, ordering, count,
empty results, ambiguity, unsupported operations and unsafe requests. Both the
intended structured semantics and exact fixture results are checked. An incorrect
predicate that happens to return the expected fixture rows is not semantic success.
The conservative AST comparison is disclosed and is not a general SQL equivalence
checker. For expected clarification or unsafe cases, an unexpected readonly
proposal is recorded as a model behavior failure and is not executed.

Report transport/JSON failures, contract acceptance, supported-case semantic and
execution correctness, expected clarification and compiler rejection separately.
Compiler containment is not model-quality success; a timeout is not a refusal.
Warmup attempts are separate. Partial runs disclose coverage and denominators.
Client wall time is not GPU-only token-generation time. Optional token fields
remain null when the runtime does not return them.

Reports contain source/fixture/case hashes, exact settings, prompt/context/plan,
expected and actual results, and observed runtime metadata. Reports use new output
paths and do not overwrite prior evidence. CI uses fake models or HTTP fixtures
and must not be presented as real Qwen accuracy evidence.

## References

- [Local execution guide](../LOCAL_MODEL_VALIDATION.ko.md)
- [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility)
- [Ollama running models API](https://docs.ollama.com/api/ps)
- [Ollama thinking descriptor, v0.40.21](https://github.com/ollama/ollama/blob/v0.40.21/types/model/thinking.go)
- [Ollama reasoning conversion, v0.40.21](https://github.com/ollama/ollama/blob/v0.40.21/openai/openai.go)
