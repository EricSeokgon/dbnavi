# RFC-0026 — Studio local history and selected receipt verification (draft)

This increment completes the v0.5 alpha.8 history milestone. It reuses the
local audit and synthetic change stores from RFC-0011/0017. It does not add a
wire/MCP method or grant the ordinary Studio client a write capability.

## Query history

An explicit History refresh reads only the exact AuditStore already attached
to the workspace's AuditedService. No arbitrary file picker, backend request,
query replay or model invocation is available from this tab. With no configured
audit store the controls remain disabled. Existing direct-mode `--audit-db`
configuration is reused; managed profiles do not persist an audit setting.

The snapshot contains at most 100 most recent events from that local file.
It is explicitly **not source-scoped**: the file may contain other connections
or transports. Display only the existing fixed metadata: sequence/event ID,
operation, transport, review classification, UTC timestamps, stored status,
host elapsed milliseconds, output count/truncation, and standard error code.
SQL, parameters, row values, model questions and credentials are not recorded
or reconstructed. Host elapsed time is not a database execution benchmark.

Operation/status filters run on the already loaded bounded snapshot, without
any additional database or source request. Selected-row details contain the
same validated metadata. A refresh failure clears the prior result; source
refresh/disconnect/close clears rows, filters, selection and detail. There is
no automatic polling, replay, export or deletion control.

## Synthetic change history

The separate `studio-change` operator window has a history tab. Its explicit
refresh reads the local v2 change registry using the already validated session
source key, source binding, and write-policy fingerprint. All three predicates
are applied in SQL **before LIMIT** and ordering is newest creation time, then
plan ID. A busy shared registry cannot hide an older matching record behind
100 unrelated records. Listing uses a readonly connection and never calls
status validation, receipt lookup, approval refresh or source metadata/data
methods. It shows stored states for the configured session binding, not a live
claim about the current source. Later source identity changes are rechecked
only when a separate verification action requires them.

Only the existing write-history metadata is displayed: plan/source IDs,
plan digest, stored review/apply states, attempt ID, fixed outcome code, and
local timestamps. Old/new business values, draft content, row keys, policies
and file paths are not part of the history report. Selecting a row never
replaces the active draft or enables an apply action.

## Selected receipt verification

The operator explicitly selects a history row, chooses its original saved
registered draft, and confirms a receipt check. The history reference is
validated and the draft plan ID **and** digest must match it. Perform all
existing draft/schema/source/policy checks using a separate StudioChange
instance with apply disabled. Recheck the selected draft file before invoking
the existing reconciliation path. A mismatch must fail before source receipt
lookup. The active operator workspace's draft, candidate, saved path and report
are preserved.

Receipt verification reads the fixed synthetic source receipt and may update
only the local registry under RFC-0017. An exact MATCHED receipt permits
APPLYING/COMMIT_UNKNOWN to become APPLIED with RECONCILED_COMMIT. ABSENT,
MISMATCH, CONFLICT, NOT_ATTEMPTED, or unavailable evidence must not enable
retry, renew approval or infer a rollback. No business UPDATE or compensating
change is invoked. `source_write_performed` and `retry_permitted` remain false.
The verification result is displayed separately from historical rows; refresh
history to load any changed local state. Selection changes invalidate the
previous selection's receipt detail.

PostgreSQL receipt lookup uses the existing reader path and does not need
writer credentials. Source identifiers and digests are sensitive metadata;
these local stores and checks do not provide authenticated independent
approval or tamper-evident centralized auditing.

## Validation and bounds

Reject unexpected report/row keys, duplicate IDs, invalid UUIDs/digests,
invalid timestamps, enum mismatches, booleans used as integers, oversized
values, invalid nullability, and excessive event counts before rendering.
Bound the raw SQLite row length before history SELECT and the detached JSON
report size. Validate raw `truncated` as NULL or integer 0/1 before converting
it to a Boolean; truthy arbitrary values are invalid. Errors exposed to the
UI use fixed public messages rather than SQLite diagnostics or raw file paths.
Stored states are intentionally not advanced by listing, even when their
timestamps have expired; the existing action paths remain authoritative.

## Verification

Controller tests cover configured/disabled history, exact metadata/privacy
shape, malformed local records and byte/count limits, filtering before LIMIT,
readonly listing, draft/reference mismatch, isolated verification, matching
and missing/mismatched receipt behavior, and no source-write dispatch.
Actual Tk smoke scripts exercise query history and synthetic change history
on SQLite/PostgreSQL in CI, including selection/filter/refresh lifecycle and
receipt checks. The Windows job covers controller tests and Tk availability;
native Windows visual acceptance remains separate. Existing Core Read,
PostgreSQL, governed apply and Studio regressions remain required.

Related [issue #76](https://github.com/EricSeokgon/dbnavi/issues/76), parent #9.
Actual model validation #24, compensation, production writes, installers and
centralized audit are outside this increment.
