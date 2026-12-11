# RFC-0037 — Connection readiness and guarded Studio dialogs

Status: implemented; local regression and exact feature-commit CI passed · 2026-12-11

## Problem and increment

The RFC-0036 Windows portable app can use an external Java runtime and JDBC
driver to open a local PostgreSQL read workspace. The connection manager still
enabled Test/Open for an edited saved profile and reported profile failures
through query-oriented messages such as checking SQL and bind values. Users
needed to submit an action before learning which local input was incomplete.

Password and delete dialogs also run nested Tk event loops. A returned password
or confirmation belongs to the profile and form that opened that dialog. It
must not authorize an action after the selection, scope, form or saved revision
has changed, including a field that changed and was then restored.

This increment adds pure form readiness, fixed field and operation guidance,
and post-dialog context checks. Its implementation baseline is main
[`86ed45c43219ed54ee81abaebbd582d6ab6a4013`](https://github.com/EricSeokgon/dbnavi/commit/86ed45c43219ed54ee81abaebbd582d6ab6a4013),
which integrated [PR #88](https://github.com/EricSeokgon/dbnavi/pull/88).
The product remains `0.5.0-alpha.8`, Core Read remains `0.1.0-draft`, and this work
is recorded under Unreleased. No release, tag, installer or automatic update is
part of this increment.

## Pure input boundary

`studio_profiles.validate_config_syntax()` and the existing
`validate_config()` share one private validator. The syntax path checks the
same field grammar and serialized size budget without resolving paths. The
existing canonical path remains authoritative during explicit operations and
retains its public signature and resolution behavior.

`studio_profile_inputs.profile_input(values)` trims form strings, assembles
only the active engine's fields and returns an immutable `ProfileInput` value.
Its `.config` property produces an independent dictionary and allowed-table
list, or `None` for invalid input. `.field` is a fixed known field key or
`None`, and `.message` is a fixed English hint. It never includes the rejected
value or an exception message.

The form keeps the existing profile shape. An empty optional Java path or Audit
DB field is omitted. JDBC fields are omitted for SQLite; the inactive SQLite
file field is omitted for JDBC. The helper rejects unknown form fields and the
shared validator continues to reject unknown profile fields.

| Input | Existing rule exposed by the hint |
|---|---|
| Profile name | Printable text, 1–80 characters after form trimming |
| Engine | SQLite or JDBC; the manager's configured scope still applies |
| Allowed tables | 1–100 distinct lowercase identifiers, each starting with a lowercase letter or underscore; `sqlite_` names remain reserved |
| JDBC URL | Existing `localhost` or `127.0.0.1` PostgreSQL URL grammar, port 1–65535, bounded database name and no URL options |
| Reader user | Existing 1–63 character identifier rule |
| Schema | Existing lowercase identifier rule, starting with a lowercase letter or underscore; `pg_` and `information_schema` remain reserved |
| SQLite, wire, driver, Java and audit paths | Printable absolute path syntax, at most 4,096 characters; optional empty Java/audit values remain omitted |
| Complete configuration | Existing bounded JSON representation and valid encoding |

The syntax helper does not resolve symlinks, inspect files, search PATH, check
executable permissions, load a profile/audit store, launch Java, open a socket,
query a source or contact a model. Unicode paths remain structurally accepted,
and classpath files do not acquire a new `.jar` suffix requirement. The existing
Windows Java code-page limitation and ASCII-path recommendation in RFC-0036
continue to apply.

## Manager controls and feedback

The manager registers local variable-change callbacks after its widgets exist.
Programmatic New/Load changes are batched; a form revision still records edits
for dialog-context checks. Closing the manager removes the callbacks.

| Manager state | Save | Test / Open | Delete |
|---|---|---|---|
| Invalid active input | Disabled, with fixed field hint | Disabled | Available for an existing supported selected profile |
| Valid new profile | Available | Disabled until saved | Disabled |
| Valid edited profile | Available | Disabled until saved | Available |
| Valid unchanged saved profile | Available | Available | Available |
| Busy, open workspace, active confirmation or closed manager | Disabled | Disabled | Disabled |
| Unsupported engine/profile under the manager's scope | Disabled | Disabled | Disabled |

New and Reload, field editing and Browse retain the existing lifecycle/scope
guards and are also blocked while a confirmation dialog is pending. Reentrant
action calls cannot open a second password/delete prompt or schedule work.

Readiness has its own wrapped label in the scrollable form. It does not overwrite
the operation status, such as a successful connection check, saved-profile
result, failure or disconnect. Direct calls to Save/Test/Open still enforce the
same readiness conditions; disabled buttons are not the only guard. A rejected
direct action can focus the corresponding field using the fixed field key.

Valid syntax is not a successful connection test. A path may be nonexistent,
unreadable, aliased, incompatible with the selected runtime or unsuitable for a
source. Save retains canonical validation and store/file separation checks.
Test/Open retain canonical settings, saved-revision, external runtime, audit and
source-policy checks. Those explicit checks may fail after the form reports
that saved settings are ready.

## Password and delete confirmation context

Before opening either dialog, capture the selected profile object, supported
engine scope, all form values, the form revision and the prior status. Set a
pending-dialog flag that disables other actions and prevents nested prompts.
Clear the flag in `finally`, restoring controls only if the manager remains open.

After the dialog returns, require the same profile identity, scope, values and
form revision, an open idle manager and no active workspace. A change followed
by restoration still invalidates the dialog because its form revision differs.
Selection changes to a different but equal profile object also invalidate it.
Discard stale returned values before constructing a worker or deleting settings.
Keep any newer selection/lifecycle result instead of replacing it with an older
dialog error or cancellation message.

For JDBC Test/Open, canonical settings and the saved profile revision are checked
before the password prompt and again after a valid password is returned. Empty,
oversized or NUL-containing passwords are rejected without dispatch. The existing
`probe_profile()` revision checks before and after discovery remain in place;
the UI guard does not replace them. A password is used only by that explicitly
requested connection and is not saved to the profile.

Delete refers to the captured saved profile, independently of whether its
current unsaved draft is valid. After a positive, unchanged-context confirmation,
check the saved revision and delete that exact record using the existing
revision-guarded store operation. An edited draft is never saved as a side effect.
Profile deletion retains its existing behavior of leaving source and audit files
unchanged.

## Worker scheduling and failure cleanup

After all explicit connection guards pass, register the Tk completion poll before
starting the background thread. If poll registration fails, no worker is started
and no source can be dispatched by that attempted action. If thread startup
fails, cancel the exact poll registered for that attempt, clear its stored token
and restore the manager's idle controls with fixed operation guidance.

This ordering prevents an unobserved connection attempt when the UI cannot
register completion handling. Three focused manager tests cover successful
poll-before-thread ordering, registration failure without worker dispatch, and
thread-start failure with exact poll cancellation and state restoration.

## Fixed operation errors

`profile_error(exc, action=..., engine=...)` is local to connection-manager
load/save/delete/connect actions. It selects fixed text from the existing
allowlisted `NaviError` codes and a trusted action/engine context. Unknown errors
or codes become the existing source-unavailable category. No exception string,
path, SQL, password, process output or rejected field value is interpolated.

Invalid profile input receives connection-field guidance. Revision/access
conflicts direct the user to reload/check permissions. JDBC source-unavailable
guidance lists local PostgreSQL, reader settings, Java/JAR files and optional
audit setup as things to check. It does not assert that the password is wrong,
that Java is missing or that a particular JAR caused the failure. The normal
wire protocol and its error vocabulary are unchanged. The diagnostic-only
subprocess observer is not reused in ordinary GUI operation.

## Verification requirements

Headless tests use Tcl variables and widget stubs for manager behavior. They must
establish the following observable properties rather than claim desktop QA:

1. Fixed hints cover malformed and boundary inputs while preserving strict
   canonical validation, optional-field compatibility and Unicode paths.
2. Typing/readiness never invokes filesystem resolution, store access, process,
   network, source or model work; immutable results do not share mutable lists.
3. Save/Test/Open states follow valid/new/saved/edited forms, Delete remains
   independent of invalid drafts, and readiness preserves operation status.
4. Busy/closed/workspace/scope states and direct method calls cannot dispatch.
5. Canceled, invalid, changed-and-restored or stale password dialogs cannot start
   a worker; external saved-revision changes are caught before dispatch.
6. Stale delete dialogs cannot delete a newly selected profile or overwrite a
   concurrent edit; source, profile and audit files are preserved as applicable.
7. Raw local/worker/dialog exception details never reach displayed guidance.
8. Actual Tk connection smoke exercises input edits, button states,
   readiness/status separation and ordinary password/delete prompts. Stale modal
   callback drift is exercised through headless Tcl tests; this is not a claim
   of native desktop interaction or manual file-dialog QA.

Run the full Python regression and existing Linux/Windows source Tk checks.
Existing actual frozen SQLite/JDBC diagnostics and final ZIP re-execution remain
required, including keyboard and synthetic 100%/125%/150% layout checks for the
additional label. This increment does not change CI workflow definitions,
runtime-report schemas or required check names.

## Evidence and remaining limits

The local full regression ran **633 tests: 618 passed, 15 environment skips,
no failures**, in **20.926 seconds**. The **34 added tests** comprise 14 pure
input/error tests and 20 manager tests; they are already included in the full
suite. The existing environment skips are not counted as passes or replaced by
headless checks.

Feature commit
[`f1ee4f8183b9349328fd9a7f853ecd0a64455a2a`](https://github.com/EricSeokgon/dbnavi/commit/f1ee4f8183b9349328fd9a7f853ecd0a64455a2a)
in [PR #91](https://github.com/EricSeokgon/dbnavi/pull/91) passed its
[Reference push](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803)
and [Reference PR](https://github.com/EricSeokgon/dbnavi/actions/runs/48772285509)
workflows at that exact head. The separate
[Java/PostgreSQL push](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570)
and [PR](https://github.com/EricSeokgon/dbnavi/actions/runs/48772285798) gates are
also complete and successful at the same head.

The [Java/PostgreSQL job](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570/job/149939200051)
ran **633 tests: 628 passed, 5 Windows-only skips, no failures**, in **23.793
seconds**. Its separate governed PostgreSQL apply suite passed **9/9 tests** in
**79.175 seconds**. Live JDBC/MCP and actual Tk SQLite/PostgreSQL explorer,
SQL/CSV, AI controls, connection readiness and managed audit, Performance,
History and isolated synthetic-change paths passed. These overlapping results
are not added into a larger test total and do not claim new real-model quality.

The [Windows source job](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/job/149939200567)
ran **395 tests: 393 passed, 2 platform-specific skips**, in **39.631 seconds**.
The skips cover POSIX executable mode and case-colliding file names. The actual
frozen EXE and final extracted ZIP passed **13 SQLite checks, 11 JDBC checks and
12 final archive checks** under scope `sqlite_jdbc_external_portable`. The owned
PostgreSQL fixture was stopped after verification.

The matching [feature ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/artifacts/16517338935)
contains **1,008 files**, is **14,336,712 bytes**, and has SHA-256
`7576ae6f78799dd144cf33c0836722d55a9f68178cb68d4e85b17cbe6f65373c`.
Build report source/bytes/SHA-256 match uploaded artifact metadata. The artifact
expires **2026-12-25 20:23:08 KST (11:23:08 UTC)**. Its frozen runtime is Python
3.12.10 x64, Tcl/Tk 8.6.15 and SQLite 3.49.1.

These results belong to the feature revision; later documentation/main commits
need their own gates and artifacts. RFC-0036 artifacts remain historical and do
not contain this increment.

Input readiness does not establish file existence, Java/JAR version or integrity,
runtime availability, database connectivity, credentials, schema permissions or
model quality. Native Windows DPI/mixed-monitor behavior, physical keyboard and
screen-reader use, and native file-dialog usability still require separate
operator-machine checks. Distribution/signing/installer work remains separate.

## Related implementation and specifications

- [Input helper](../../dbnavi/studio_profile_inputs.py)
- [Shared profile validation](../../dbnavi/studio_profiles.py)
- [Connection manager](../../dbnavi/studio_connections.py)
- [Connections guide](../STUDIO_CONNECTIONS.ko.md)
- [RFC-0030: profile audit settings](0030-studio-profile-audit.md)
- [RFC-0034: keyboard navigation and profile file selection](0034-studio-keyboard-file-picker.md)
- [RFC-0035: scaled layout](0035-studio-scaled-layout.md)
- [RFC-0036: external Java/JDBC](0036-studio-portable-jdbc.md)
