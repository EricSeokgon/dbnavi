# RFC-0029 — Studio AI query input readiness

Status: implemented local host UI increment · 2026-12-10

## Observed problem

The Source explorer selection and AI query metadata selection are independent.
An operator selected `orders` in the explorer while the AI list contained no
selection. Generate was enabled because the pane checked whether table names
existed, rather than whether any were selected. The controller correctly rejected
the empty scope before inference, but the UI displayed a generic SQL/bind error.

## Proposed behavior

Generate is available only with an idle connected workspace, one to four selected
visible AI tables, the required local inputs within their existing bounds, and
fresh metadata-transfer consent. Local readiness does not infer that a server is
running or that a model supports a reasoning option. It must not contact a source
or model, automatically select a table, or expand the metadata scope.

A short readiness hint next to the generation controls identifies the next action:
select tables in this AI list, enter the question/model/configuration, or authorize
the transfer. The hint explicitly distinguishes the AI list from Source explorer.
Updating a local field reevaluates readiness; the current proposal and consent
continue to be invalidated under the existing rules.

Click/keyboard/programmatic invocation still validates before scheduling a worker.
Invalid local fields receive fixed, specific operator guidance. This guidance is
generated only by local input checks; raw backend/model exception text remains
hidden behind the existing public error mapping. The status should never imply a
model timeout or SQL error when no model call was started.

Readiness guidance remains separate from the original review JSON and completed
read status. No execution state, request envelope, consent, exact-review guard,
one-shot correction policy, endpoint policy, model prompt, or database access rule
is changed. It does not add model calls, cancellation, retries or saved settings.

## Compatibility and validation

Valid inputs preserve the existing request and model settings. Existing external
SDK callers still use StudioAssistant's authoritative validation. Source explorer
selection remains independent; no implicit consent or automatic scope selection.

Positive tests cover a selected table, required inputs, explicit consent and the
existing 180/none path. Negative tests cover an empty AI selection despite visible
names/explorer selection, more than four tables, blank required fields, invalid
limits, and no consent. Verify that no worker/model/source action is scheduled,
guidance is local and specific, and input changes clear stale proposals/consent.

Update the actual Tk smoke to check Generate disabled with visible but unselected
tables, the readiness hint, and re-enabling only after selection and fresh consent.
Run the CONTRIBUTING-required full Python regression suite. Headless control tests
are software evidence; actual native Windows display QA remains a separate check.

## Local validation record

On 2026-12-10, all 25 targeted AI tests passed, including eight new readiness
tests. The full Python suite ran 349 tests in 25.954 seconds: 336 passed and 13
were skipped (three Windows PowerShell tests and ten Java wire integration tests
requiring a built JAR). No failures occurred. The updated display smoke compiled
and the diff whitespace check passed. No display/Xvfb was available to run the
new actual Tk smoke in that development environment.

## Operator Windows validation

On 2026-12-10, the operator supplied Windows PowerShell output showing all 25
targeted AI tests passing in 0.530 seconds and four PASS records from
`python -m scripts.verify_studio`. The actual Tk SQLite smoke covered filtered
explorer/ERD, editor/completion/results, metadata/read policy, and AI selection
readiness/model controls/consent/exact review/read/refresh. This closes the native
display execution gap for this increment. The 0.530-second duration belongs only
to the targeted tests. The smoke uses a mock model and a disposable SQLite source;
it does not establish additional real-model accuracy or PostgreSQL coverage.

## References

- [Reviewed AI query](0023-studio-ai-query.md)
- [Query model controls](0028-query-model-controls.md)
