# RFC-0012 — Local query diagnostics and reviewed correction (draft)

Profile label: query-diagnostics/0.1-draft. Optional host-side CLI/Python
helpers, not new Core Read/MCP operations. No model or database connection
is required for diagnose, analyze-plan and stats.

## Error classification
Map only the existing standard error codes to fixed categories and suggestions.
A code does not prove the root cause. QUERY_FAILED alone is a candidate for
one-shot replanning after a reviewed dispatched read failure. Never auto-retry
SQL_DENIED, OBJECT_NOT_FOUND, QUERY_TIMEOUT, SOURCE_UNAVAILABLE, RESULT_LIMIT,
or other failures. Audit failure/unknown outcome must not trigger repair.

## Non-executing plan analysis
Accept a successful query.explain result, analyze=false and
execution_performed=false. Bound input size and plan rows; match a limited
set of native node labels (SQLite scan/index/temp B-tree; PostgreSQL sequential
scan/index/bitmap/sort/join/aggregate). Unrecognized lines count as other.
Do not interpret predicate text as a node. Return counts, fixed heuristic hints
and truncated flag, never raw plan text, object names, predicate values or costs.
Scan/index/sort presence alone does not demonstrate a bottleneck. No actual
runtime, index DDL, automatic tuning, plan-equivalence or speedup claims.
Optimizer-specific formatting may not be recognized.

## History statistics
Summarize at most 100 latest returned local-audit events. Classify all statuses.
Success-rate denominator = succeeded + failed + denied; exclude cancelled,
started and unknown. Return null for an empty denominator. Report mean,
nearest-rank p95 and max host elapsed milliseconds separately for classified
attempts and successful attempts, with sample counts. This is a local bounded
window, not all-time or database-only latency. Do not export individual audit
IDs or event content. Counts and timing can still be sensitive.

## Explicit one-shot correction
ask --execute --repair-on-failure is opt-in. After an interactive confirmed
dispatch returns QUERY_FAILED with matching request ID, offer REPLAN.
Rebuild current authorized metadata with the original operator-selected scope
and same row/time bounds. Send the original authorized question, fresh context
and fixed QUERY_FAILED diagnostic to the same local model. No previous SQL,
parameters, backend error text or result rows are sent. Validate a new
structured plan; unchanged requests are not dispatched. Clarification, invalid
plans or model errors end the correction attempt. If a distinct proposal is
available, display it and require a separate EXECUTE confirmation. No loop,
automatic execution, privilege escalation or writes. Both reviewed dispatches
use the existing audit wrapper when enabled. SDK use remains operator trusted.
Actual Ollama/Qwen quality and offline behavior stay deferred in #24.

## Limitations
No full SQL formatter, actual runtime benchmark, specific index DDL advisor,
cross-engine cost comparison, persistent repair history or multi-join expansion.
The replan is a new candidate, not proof of fixing the prior error.
Related #34.
