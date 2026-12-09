# RFC-0020 — Local Studio connection profiles and isolated read sessions (draft)

Extends RFC-0019 without changing Core Read or MCP. The operator can manage
local source configuration using the desktop GUI. This is not an authentication
or multi-tenant boundary, remote connection broker, credential vault or write UI.

## Storage

Explicitly initialize a separate local file with
`dbnavi init-studio-profiles --profile-db PATH`. Never overwrite existing files.
The version-1 profile database has a fixed application ID and strict table/index
definition, at most 100 profiles, a 32 KiB encoded configuration limit and an
8 MiB main database page limit. Journal files are not covered by that page limit.
Use a private trusted directory; initialization requests POSIX mode 0600.
Windows inherits local ACLs. Store IDs, revision, display name and exact
validated connection configuration only. Name uniqueness is SQLite NOCASE
(ASCII case-insensitive). Edits/deletes use BEGIN IMMEDIATE and revision
checks; stale records cannot overwrite newer records. No automatic migration.
Deleting a profile removes its settings, not source objects or data.
It is not forensic secure deletion.

SQLite profiles store absolute database path and explicit lowercase ASCII
table allowlist (1–100 distinct names). JDBC profiles store absolute trusted
wire and PostgreSQL driver JAR paths, an explicit loopback PostgreSQL JDBC URL
without parameters, reader user, schema and allowlist. Only the currently
supported local SQLite and PostgreSQL read adapters are supported.
Unknown fields, embedded URL credentials, unsupported URLs/identifiers and
relative paths are rejected. The profile file cannot be used as the source
or as a JAR, including a detected hardlink. Filesystem paths and JARs are
trusted operator configuration, not untrusted imports. Local paths/usernames
are sensitive configuration; protect this file and never commit real profiles.

## Credentials and connection checks

No password field exists in the profile schema. JDBC Test connection and
Open workspace each request the password in a masked local dialog. The
password is held in process memory for that operation/session; it is not
saved, sent to a model, placed in command-line arguments, or written to
application logs. This does not guarantee memory zeroization or OS/process
inspection protection. No credential manager/keyring yet.

Managed JDBC subprocesses use a copy of the explicit profile read settings
rather than the ambient DBNAVI source settings. Remove inherited DBNAVI_ and
PG-prefixed variables before inserting the five reader settings. Do not modify
the parent process environment. The trusted Java executable/JARs and local
operator environment remain prerequisites. The operator must use a least-
privilege read account; this is not an independent role audit or native
remote/TLS security configuration. Direct CLI/JDBC behavior is preserved.

Test and Open validate the selected saved revision, actual supported read
capabilities and schema.list response, rechecking the profile revision before
returning. An empty visible table list may be a valid connection, not proof
of broad privileges. These are request-based probes, not persistent socket
sessions. Query requests continue to use the existing read-only backend.
No source data rows are read by Test connection.

## Workspace lifecycle

Launch `dbnavi studio --profile-db PATH` as an alternative to direct source
arguments. Mixed source/wrapper configuration is rejected. The manager
provides New, Save, Reload, Delete with confirmation, Test connection and
Open workspace. Test/Open require saved current settings. A worker performs
source checks without calling Tk; controls are disabled while busy. On
success Open creates a fresh read-only Studio window and hides the manager.
Disconnect closes that window, drops the client reference and restores the
manager. The next connection starts with an empty editor, binds and result
grid; only one workspace is open at a time. No cross-source query or session
pool, hard cancellation, export, AI, write or approval controls.
[RFC-0030](0030-studio-profile-audit.md) subsequently adds an optional initialized
local audit file to each managed profile, reusing the existing audit wrapper.
Context/glossary configuration remains outside managed mode; the direct Studio
launch still supports its existing flags.
All sources must be trusted and disposable for this alpha.

## Verification

Storage/controller tests cover persistence, revision conflict, source aliases,
strict config, JDBC subprocess environment isolation, actual SQLite and CLI
gates. Linux display-backed tests exercise create/test/open/disconnect/switch/
edit/delete and real PostgreSQL read through the managed JDBC path. Windows
CI covers controller tests and Tk availability, not native visual appearance.
Actual model accuracy remains deferred in #24; parent Studio MVP #9 is open.
Related #58.
