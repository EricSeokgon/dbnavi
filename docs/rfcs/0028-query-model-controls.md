# RFC-0028 — Model request controls for CLI and Studio queries

Status: experimental host interface proposal · 2026-12-10

## Motivation and scope

The synthetic local evaluation can explicitly use a 180-second model timeout
and `reasoning_effort=none`, while `ask` and the Studio AI query pane currently
construct the same transport with its 20-second default and no reasoning field.
Expose those existing controls in the two read-query hosts so an operator can
use the settings already validated for their local model.

This increment does not change a Core Read/MCP method, SQL grammar, database
query limit, model prompt, default server/model setting or write workflow.
`propose-change` and the governed-change Studio pane remain outside this scope.

## CLI interface

`dbnavi ask` adds `--llm-timeout SECONDS` (integer 1–600, default 20) and
`--reasoning-effort {off,none,low,medium,high,xhigh}` (omitted by default).
The shared transport validator rejects invalid controls before source/model
work. The chosen controls reach `LocalChatModel` for both initial planning and
the existing explicit one-shot correction. `--timeout-ms` continues to limit
the database read independently; its help text makes that distinction explicit.

The model timeout is the existing HTTP transport timeout, not a new wall-clock
deadline or cancellation mechanism. A reasoning name is only a requested option;
the selected server/model must support it. Do not infer a server thinking mode
from an accepted request or an omitted usage field.

## Studio interface and lifecycle

The AI query pane exposes `Model timeout (s)` and a read-only `Reasoning effort`
selector. `Server default` omits the reasoning field, while `none` sends the
literal string `none`; they are distinct choices. The existing database limit
is labelled `DB timeout (ms)`. New model controls remain in memory for this
panel/session, like endpoint and model name, and are not added to saved profiles.

`StudioAssistant.generate` accepts keyword controls `llm_timeout_seconds=20`
and `reasoning_effort=None` without changing existing positional parameters.
Its frozen settings and exact review display record these choices. Both initial
planning and explicit correction pass them to the model factory. A model factory
must accept the existing transport's `timeout` and `reasoning_effort` keywords.

Changing either control invalidates the current proposal and its consent just
like changing the question or selected tables. The same-input check includes
both controls before execution or correction. Controls are disabled while the
workspace is busy; the effort selector returns to read-only, not editable, when
enabled. Invalid values are rejected before model or metadata access, including
when a fake model factory is supplied. Correction uses the frozen settings.

## Compatibility and authority

Omitted controls retain a 20-second timeout and no `reasoning_effort` field.
The max output budget remains 1024. Existing SDK positional calls and database
request envelopes are compatible. Dependency-injected Studio factories must
accept the transport keywords; internal tests and display fixtures are updated.

Each model call still requires the existing metadata-transfer consent. Generated
requests still require separate exact review and explicit execution confirmation.
No query auto-execution, retries, row/result transfer, credentials, non-loopback
endpoint, proxy routing, persistent settings or extra model authority is added.
Larger timeouts can occupy the serialized worker longer, up to the existing
transport maximum; hard cancellation is not introduced.

## Validation and examples

Positive fixtures cover default omission, explicit `180`/`none`, distinct DB and
model timeouts, reasoning-field serialization, exact review, and one-shot repair
preserving controls. Negative fixtures cover zero/over-limit/noninteger timeout,
unsupported effort, missing consent and changed-control invalidation. Invalid
settings must not access a source or call a model. Tk smoke coverage checks both
new controls, busy/read-only state and proposal invalidation.

Run the required full Python regression suite. Use a local HTTP fixture to verify
the CLI and Studio request plumbing; fake responses prove software behavior, not
Qwen accuracy. A final operator smoke test uses a newly created synthetic demo
and the real previously evaluated model, with explicit `180`/`none`, followed by
the existing read review if execution is requested.

```powershell
python -m dbnavi ask "orders의 id와 amount를 amount 내림차순으로 보여 주세요." --db demo.sqlite --allow-table orders --table orders --model dbnavi-qwen38-eval:4k --llm-timeout 180 --reasoning-effort none --allow-metadata-to-model
```

## References

- [Query agent](0008-query-agent.md)
- [Studio reviewed AI query](0023-studio-ai-query.md)
- [Local model evaluation](0027-local-model-evaluation.md)
