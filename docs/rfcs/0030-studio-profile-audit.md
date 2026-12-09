# RFC-0030 — Optional local audit store for managed Studio profiles

Status: implemented; operator Windows SQLite validation completed · 2026-12-10

Live PostgreSQL managed-audit coverage is included in the extended
`verify_studio_connections --postgres` scenario. It checks metadata probes,
read/denial history, local statistics, unaudited-session isolation and invalid
audit stores before JDBC construction. The [validation procedure](../STUDIO_VALIDATION.ko.md)
requires the exact changed commit's actual Java/PostgreSQL Tk CI result; syntax
checks, mocked JDBC or an older connection smoke do not establish that result.

## Problem and scope

Direct Studio sessions can opt in to an initialized local audit file. Managed
connection profiles currently omit that setting, so their History tab and local
audit statistics cannot use the existing audit wrapper. Reuse that wrapper with
one explicit optional profile field, without changing Core Read, the audit
schema, the model contract, or source write authority.

## Profile configuration and compatibility

Both SQLite and JDBC configurations MAY include `audit_db`, an absolute path to
an existing operator-initialized local audit file. Use the existing `init-audit`
command for exclusive initialization. Saving a profile does not initialize,
truncate, migrate, or test-write an audit file. Configuration validation checks
the path shape; Test/Open check the existing audit store's schema and availability.

Omission preserves the current behavior and exact legacy configuration shape.
Do not add a null/empty default to existing records. If supplied, the value must
be a nonempty valid absolute path; null, empty, relative and unknown fields remain
invalid. Clearing the GUI field omits the key on the next explicit Save. Existing
v1 profile storage DDL, application ID, user_version and revision checks remain
unchanged. New readers accept existing profiles. Older strict readers reject a
configuration containing the new field rather than silently dropping auditing.

The profile stores only the audit file path, not queries, results, passwords or
audit contents. Deleting a profile or removing its audit setting does not delete
the audit file or its events. A shared audit file retains its existing file-wide
scope: events are not filtered or attributed by profile/source. No profile ID,
source ID, raw SQL, parameters, questions or result rows are added to the audit
schema.

## File separation and session construction

`audit_db` must be distinct from the profile store and, for SQLite, the source DB.
For JDBC it must also be distinct from the wire and driver JAR files. Check both
resolved-path equality and detected same-file aliases/hardlinks. Apply separation
on Save and again before opening a session; it must not depend only on validation
performed at save time. Existing profile/source/JAR separation remains intact.

Test/Open first verify the saved profile revision and file separation. When audit
is configured, validate the existing AuditStore before source discovery or JDBC
dispatch. A missing, malformed, or unavailable audit store fails the connection
attempt; never fall back to an unaudited session or create the file. Then wrap
the existing read backend as `AuditedService(backend, audit_store, 'cli')` before
building StudioClient. Preserve explicit isolated JDBC read settings and the
existing final profile revision check after discovery.

Connection checking performs capabilities/schema discovery only. These operations
are not audit events and do not read source data rows. Read-only validation of an
audit file does not guarantee that later event writes will succeed. Actual reads
and explains retain the existing behavior: a failed audit start prevents dispatch;
a failed completion withholds the result. Studio review classifications are not
expanded by this increment.

## User interface and lifecycle

Add `Audit DB (optional)` with an existing-file Browse action for both engines.
Explain that the chosen audit file enables local History/statistics and that a
shared file may contain other sessions. Empty means the existing unaudited mode.
Require Save before Test/Open, with controls blocked during connection checks or
an active workspace. New/Load/Edit preserve the optional field correctly.

The existing History and Performance controllers discover the AuditedService
wrapper. Reuse their bounded file-scoped display and privacy checks. Update
guidance that currently says auditing is available only in direct Studio mode.
Switching workspaces keeps the existing fresh-session lifecycle; a later profile
must not inherit the previous audit store or loaded history. Explain remains an
independent `--enable-query-explain` choice. Managed CLI launch continues to reject
mixed direct-source `--audit-db` arguments because the saved profile owns this
choice. Context/glossary configuration is still outside this increment.

## Trust and limits

Profiles and audit files remain trusted operator-owned local configuration, not
a multi-tenant or tamper-proof boundary. Detected aliases are rejected at the
documented checks; this does not introduce an OS-level defense against concurrent
hostile filesystem replacement. The source read policy, credential isolation,
metadata-transfer consent and reviewed execution rules remain unchanged. Audit
selection itself does not authorize model calls, source writes, exports or replay.

## Verification

Positive and negative coverage must include:

- Exact legacy configuration compatibility, optional path persistence, explicit
  removal, and continued rejection of unsupported fields/credentials.
- Audit/source/profile/JAR same-path and hardlink rejection, including a changed
  on-disk alias detected at session open, before source work.
- Missing/wrong audit file failure without creation, source dispatch or silent
  fallback; metadata-only probe with unchanged audit contents.
- Actual SQLite read/denial events, privacy-minimized History/statistics, optional
  Explain, and inherited audit-start failure behavior.
- Separate profiles and audit stores, unaudited sessions, and revision conflict
  before/after discovery. Mock JDBC verifies explicit settings and local-only audit
  configuration without claiming a live PostgreSQL execution.
- GUI configuration/load/clear, field and Browse availability for both engines,
  Save-before-open, and busy/workspace guards.

Extend the existing actual Tk connection smoke to select an audit file, test
without adding events, open/read/view history/statistics, and switch to an
unaudited profile without retained history. Keep all fixtures disposable. Run
the required full Python regression suite. Operator Windows results for the
prior increment do not substitute for this new GUI path; report native display
and live PostgreSQL validation separately.

## Local validation record

Local verification on 2026-12-10: 26 targeted profile tests passed (nine existing
and seventeen new), with no skips. The full suite ran 366 tests in 26.283 seconds:
353 passed and 13 were skipped (three Windows PowerShell and ten Java wire tests
requiring a built JAR). The extended connection smoke compiled and whitespace
checks passed. No display/Xvfb was available to run the new Tk path here; JDBC
audit integration was checked with a mocked subprocess, not a live PostgreSQL
server. Prior operator Windows smoke results apply to the earlier increment.

## Operator Windows validation

On 2026-12-10, the operator supplied output showing all 26 targeted profile tests
passing in 1.680 seconds, without skips. The extended actual Tk SQLite connection
smoke reported managed audit, local history/statistics and isolated profile
lifecycle success, followed by the final completion message from the checked
PowerShell block. This verifies the new audit selection, metadata-only probe,
read/history/statistics and unaudited-profile switch path on that Windows setup.
The targeted-test duration is not a product latency measurement. JDBC remains
mock-verified for this increment; live PostgreSQL and manual display/accessibility
QA are separate. Earlier Tk PASS log counts overlap with this extended scenario
and are not a count of additional independent tests or feature areas.

## References

- [Local audit contract](0011-local-audit.md)
- [Studio connection profiles](0020-studio-connections.md)
- [Studio performance](0025-studio-performance.md)
- [Studio history](0026-studio-history.md)
