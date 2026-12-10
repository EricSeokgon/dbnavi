# RFC-0036 — External Java/JDBC in the Windows Studio portable app

Status: implemented; exact feature-commit CI and frozen PostgreSQL verification passed · 2026-12-10

## Problem and increment

RFC-0033 through RFC-0035 deliberately limit the frozen Windows app to SQLite.
Source Studio already supports operator-configured local PostgreSQL through
Java/JDBC, but a frozen process has different DLL search state. Enable that
existing managed read workflow in the portable app only with an external Java
execution boundary and an actual frozen PostgreSQL verification gate.

This increment keeps the product version at `0.5.0-alpha.8`, the Core Read
specification at `0.1.0-draft`, and the existing read-only/allowlist policies.
There is no release tag, signed installer, runtime auto-download, database
discovery or new real-Ollama quality claim. Java, the DBNavi wire JAR, the
PostgreSQL driver and the database server remain external to the portable ZIP.

## Managed profile compatibility

Add optional `java_executable` to JDBC profiles and an explicit **Java executable
(optional)** picker in the connection manager. The saved value is an absolute
local path. At connection time it must identify an existing native executable;
Windows requires `.exe`. Include that path in the existing separation and
protected-file rules. It must not alias the profile store or configured audit
file. Selecting or saving a path must not execute Java or probe a source.

Absent `java_executable`, existing source profiles continue to use `java` on PATH.
Frozen Windows resolves that legacy default from a sanitized external PATH; it
does not silently search the working directory or run a batch wrapper. An
explicit configured executable that is unavailable fails rather than falling
back to another Java installation.

The normal portable launcher enables both SQLite and JDBC in the existing
manager. The existing restricted-engine manager option remains available for
callers that explicitly request SQLite only. Profiles continue to request a
password separately for each Test/Open action; no credential is added to the
profile format, command line or diagnostic configuration. Managed JDBC keeps
its explicit reader environment and excludes ambient DBNavi/PG source or writer
settings. Optional audit remains a separate local file, with unchanged history
scope and metadata-only recording.

## External Java execution

Use the existing source `subprocess.run` path outside frozen Windows. In the
frozen Windows path, copy the child environment, remove PATH entries anchored
inside the bundle and PyInstaller's private `_PYI*`/`_MEIPASS2` variables, and
retain the explicit reader configuration and system variables. Compare Windows
path components and case, including existing junction aliases. Do not mutate
the parent environment.

Resolve the external executable before process creation. Use an argument vector
with stdin/stdout/stderr pipes, no shell and no console window. Reject a bundled
executable, a batch wrapper or a relative executable path. The Java request and
response keep the existing bounded wire format and error vocabulary.

Under one module lock, read the current DLL search directory. If it points into
the bundle, clear it for `Popen` and restore the exact nonempty prior directory
in `finally`. An empty/default directory is left untouched, since the Win32
getter cannot distinguish those configurations. Release the lock before waiting
for Java's response. Restore after a spawn failure; if restoration fails after
a child was created, terminate and reap that child before returning the existing
fixed source-unavailable error. Timeouts terminate/reap the child and retain
`QUERY_TIMEOUT`. Raw commands, paths, stderr and native exception messages must
not appear in the public error.

**Concurrency limit:** `SetDllDirectoryW` is process-wide. The lock coordinates
DBNavi's Java launch sites; it does not synchronize unrelated DLL loading in
other threads. Keep the reset interval limited to process creation and verify
the real packaged Tk/JDBC lifecycle. This mechanism is not a general-purpose
native loader sandbox.

## Separate explicit JDBC diagnostics

Retain `--check-runtime REPORT.json` as its independent synthetic SQLite check.
It must still neither launch Java nor contact a model, and all existing keyboard,
scaled-layout, SQL/CSV and lifecycle checks remain required.

Add a distinct operation:

```text
DBNaviStudio.exe --check-jdbc-runtime REPORT.json --jdbc-check-config CONFIG.json
```

This operation is mutually exclusive with normal profile/Explain launch and
the SQLite diagnostic. It requires both explicit arguments and a new report
path in an existing parent directory. Existing reports are preserved and rejected
before diagnostic work. The configuration is at most 16 KiB, accepts exactly
these fields and has no password or arbitrary command/script field:

| Field | Contract |
|---|---|
| `schema_version` | Integer `1` |
| `jdbc_url` | Existing managed-profile loopback PostgreSQL URL policy |
| `user` | Existing reader-user validation |
| `schema` | Existing schema identifier validation |
| `wire_jar` | Explicit existing DBNavi wire JAR |
| `driver_jar` | Explicit existing PostgreSQL JDBC driver JAR |
| `java_executable` | Explicit existing external native Java executable |

Read the password only from the diagnostic process variable
`DBNAVI_STUDIO_CHECK_PASSWORD`. The caller must select a disposable fixture
matching the existing `dbnavi_demo` sample. The diagnostic itself does not
initialize PostgreSQL or issue modifying source SQL. It creates and removes
temporary local profile/audit files, with paths containing Korean characters
and spaces, and drives the actual Tk manager and read workspace.

Required named checks cover saved profile settings, separate Test/Open password
prompts, actual connection and visible metadata, a parameterized bounded read,
denial of an unselected table, metadata-only local audit, History/statistics
without source dispatch, orderly close, unchanged parent environment and zero
model requests. Intentionally incorrect ambient reader/writer settings must not
override the explicit managed profile. The report contains only fixed schema,
version/runtime fields, check names and failure categories; it excludes paths,
SQL, binds, result rows, passwords and exception details. It remains bounded to
16 KiB. Only a passing report with `frozen=true` establishes frozen evidence.

The diagnostic observes each real subprocess call once and retains only a fixed
failure classification. It does not retry, change the runner's return value or
relax any of the 11 required JDBC checks. Native failures use these additional
`failure.check` stages under the existing fixed failure-code vocabulary:

| Stage | Meaning |
|---|---|
| `jdbc_java_start_failed` | External process creation or runtime-state preparation failed |
| `jdbc_java_timeout` | The Java process exceeded its time budget |
| `jdbc_java_main_class_unavailable` | The fixed DBNavi main-class-not-found marker was observed |
| `jdbc_java_runtime_unavailable` | A fixed missing-Java-runtime marker was observed |
| `jdbc_java_exit_failed` | Java returned another unsuccessful exit |
| `jdbc_wire_source_unavailable` | Valid correlated wire error reported source unavailable |
| `jdbc_wire_denied` | Valid correlated wire error reported SQL denied |
| `jdbc_wire_failed` | Valid correlated wire response reported another allowed error code |
| `jdbc_wire_invalid_response` | The bounded response did not satisfy the wire envelope contract |

Native marker checks inspect at most the first 4 KiB of stderr in memory. The
report never includes those bytes, a command/path, raw response or exception
message. Unknown detail falls back to a fixed category. The normal Studio wire
error contract remains unchanged.

## Windows PostgreSQL fixture and archive gate

Run the portable job on `windows-2025` with Python 3.12 x64, Java 21 and pinned
PyInstaller 6.22.3. Use the runner's external PostgreSQL 17 binaries to initialize
a **fresh owned cluster** under the runner temporary directory. Bind it only to
loopback on its fixture port; do not use or modify the installed PostgreSQL
service or its data directory. Generate disposable admin/reader passwords,
provision the existing demo SQL, and stop only the cluster created by this job.
Restore process environment variables and remove owned fixture files after stop.

Download only the official PostgreSQL JDBC 42.7.15 fixture dependency and require
its recorded byte size and SHA-256 before use. Build the DBNavi wire JAR from the
same checkout. Copy the external Java runtime to a bounded ASCII path with spaces,
comparing every source/copy file before executing it. Keep both external JARs in
a separate ASCII directory with spaces, outside the Korean application/config
directory ancestry. Application, configuration and temporary profile/audit paths
still contain Korean characters and spaces. Java and JAR files belong to the
build fixture and must not enter the delivered archive.

The first Windows fixture found that Temurin 21 could not find its own `java.dll`
from a Korean installation path, before Studio started. With an ASCII Java
installation, the actual frozen diagnostic subsequently classified the Korean
JAR classpath failure as `jdbc_java_main_class_unavailable`. These observations
are consistent with the Java 21 native launcher: it converts the wide Windows
command line to `CP_ACP` before parsing `-cp`, while Java installation discovery
also uses narrow Windows path APIs. Characters outside that codepage may be lost.

Use ASCII paths, with spaces permitted, for the external Java installation and
both JARs in the verified Windows fixture. Operators should choose paths that
their installed JDK's Windows codepage can represent; ASCII is the portable
recommendation. Studio does not modify Java binaries or OS locale, and does not
reject all non-ASCII operator paths. This increment does not certify arbitrary
Unicode Java/classpath support. A UTF-8 argument file or `-Dfile.encoding=UTF-8`
is not claimed as a fix: argument-file parsing and native property conversion
retain the platform encoding boundary. This limitation is distinct from the
Korean application/configuration/profile/audit paths exercised by the gate.

Extend `scripts.build_studio_windows` with explicit `--jdbc-check-config` input.
The CI gate requires combined scope `sqlite_jdbc_external_portable`; a build
without that argument records only its independent SQLite verification scope.
The absence of a JDBC fixture must never be counted as a passed JDBC check.

For both the copied one-folder bundle and the final extracted ZIP, use a
different working directory outside the source checkout, remove Python commands
from PATH, and execute both required diagnostics in the actual EXE. Preserve
the existing no-argument start and existing-store manager checks. Validate exact
report schemas/check lists, frozen status, duplicate-report refusal, unchanged
bundle/config/external dependency hashes, and profile/store preservation.
Record source SHA, scope, archive bytes/hash/member count and external dependency
hashes. Upload only after the final archive repeats the checks successfully.

## Verification and remaining limits

Feature commit
[`42ba4b021be3d2bcdd12b23d912d809733e81338`](https://github.com/EricSeokgon/dbnavi/commit/42ba4b021be3d2bcdd12b23d912d809733e81338)
in [PR #88](https://github.com/EricSeokgon/dbnavi/pull/88) passed
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121)
and [Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833126).
Its same-head [Reference PR run](https://github.com/EricSeokgon/dbnavi/actions/runs/48535846571)
and [Java PR run](https://github.com/EricSeokgon/dbnavi/actions/runs/48535846684)
also completed successfully. These results identify that feature revision;
later documentation and main revisions need their own gates and artifacts.

The actual Windows EXE and final extracted ZIP passed all **13 independent
SQLite checks, 11 JDBC checks and 12 packaging checks**. The disposable fixture
used PostgreSQL 17, external Java 21 and the pinned 42.7.15 driver. Windows source
ran **361 tests: 359 passed, 2 platform-specific skips**, in 33.953 seconds
(POSIX executable mode and case-colliding file names).
The Java-enabled full suite ran **599 tests: 594 passed, 5 Windows-only skips**,
in 23.333 seconds. Actual source Tk SQLite/PostgreSQL, managed audit,
Performance/History and existing synthetic-change regressions also passed.

The matching [Windows ZIP artifact](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121/artifacts/16401445326)
contains **1,008 files**, is **14,325,960 bytes**, and has SHA-256
`0fee245a69731d87c70018feeb6aca6a50673e8782997382ec0d00219d08e393`.
Its archive digest matches the uploaded artifact metadata. It expires on
**2026-12-24 20:30:40 KST (11:30:40 UTC)** under the 14-day retention policy.
The frozen runtime reports Python 3.12.10 x64, Tcl/Tk 8.6.15 and SQLite 3.49.1.
Earlier RFC-0035 SQLite artifacts retain their own source SHA, checksum and scope.

The current local full regression ran **599 tests: 584 passed, 15 environment
skips, 0 failures**, in 22.236 seconds. This is **44 additions** over the prior
555-test baseline: 14 external-process, 18 JDBC diagnostic, 8 packaging,
2 Windows fixture, 1 profile and 1 launcher check. The 15 skips include the prior
13 environment skips and two new Windows-only checks. Local results remain
separate from, and do not replace, the required actual Windows and
Java/PostgreSQL CI evidence.

Meaningful tests cover profile compatibility and separation, executable/path
selection, child-only environment changes, DLL reset/restoration on success and
failure, child cleanup, concurrent launch serialization without holding the
lock during response waits, configuration/report rejection, privacy and all
required frozen checks. Existing full Python, source Tk SQLite/PostgreSQL and
Java integration workflows remain gates.

The validated fixture is not broad database or Windows user certification.
Native DPI/mixed-monitor behavior, physical keyboard/accessibility and file
dialog QA remain separate. Portable connection lifecycle improvements and
versioned distribution/signing/installer/update procedures remain future work.
The app does not supply Java, PostgreSQL, model servers or models.

## Primary references

- https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#launching-external-programs-from-the-frozen-application
- https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setdlldirectoryw
- https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getdlldirectoryw
- https://docs.python.org/3/library/subprocess.html#popen-constructor
- https://github.com/actions/runner-images/blob/main/images/windows/Windows2025-Readme.md
- https://github.com/pgjdbc/pgjdbc/releases/tag/REL42.7.15
- https://github.com/openjdk/jdk21u/blob/44be5c6faa2608aa81e9bf95d7aeb669a5308e1c/src/java.base/share/native/launcher/main.c#L116-L129
- https://github.com/openjdk/jdk21u/blob/44be5c6faa2608aa81e9bf95d7aeb669a5308e1c/src/java.base/windows/native/libjava/java_props_md.c#L60
- https://docs.oracle.com/en/java/javase/21/docs/specs/man/java.html#java-command-line-argument-files
