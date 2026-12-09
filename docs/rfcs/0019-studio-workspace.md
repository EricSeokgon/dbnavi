# RFC-0019 — Read-only desktop Studio workspace (draft)

DBNavi Studio is a local desktop reference client, not a new wire protocol,
database adapter, web server or authorization boundary. The Core Read
specification remains 0.1.0-draft. This first workspace is deliberately read-only.

## Scope and architecture

The Tkinter UI is an optional standard-library desktop component. Launch with
`dbnavi studio` and the existing SQLite or JDBC connection arguments. The
operator selects trusted source paths, table allowlists, JDBC JAR/driver and
environment settings before launching. The GUI does not create or persist
connections or credentials. It uses the same service configuration as the
existing CLI. Optional --audit-db uses the existing audited service (transport
label cli, not a new audit schema). Optional metadata wrappers do not expand
the GUI's operation set.

StudioClient is a serial-use controller. It sends only capabilities.get,
schema.list, schema.describe and query.read through the configured DBNavi
service, validates envelopes, requires supported read-only capabilities and
checks visible object identity. No change operation, unrestricted driver SQL,
model/tool call, export, remote access or source file write is introduced.
The actual SQL and database privileges remain enforced by the existing
adapter, not by SQL string matching in the GUI.

## Workspace

- Source explorer lists at most 500 authorized ordinary tables in the configured
  source and schema. Refresh discards the prior snapshot and result. Duplicate
  ambiguous names or oversized metadata fail closed; narrow the allowlist.
- Describe displays current columns, native types, nullable/PK positions,
  catalog descriptions and visible declared FK pairs (not inferred relations).
  It does not read table rows. No full ERD or multi-source management yet.
- Insert SELECT template uses the exact selected table/column identifiers and
  requires confirmation before replacing a nonempty editor. The operator may
  edit the SQL. It does not execute the template automatically.
- SQL workspace accepts one supported read query and a JSON scalar array of
  bound parameters; the controller validates the input and existing backend
  executes it. Row cap 1–200 (default 100), timeout 1–5000 ms (default 1500),
  at most 128 result columns and existing wire/result budgets. Actual result
  limits and SQL grammar depend on the backend. No SQL write, multi-statement
  execution, automated tuning or editor-to-LLM transfer.
- Results display JSON notation, including exact tagged numeric cells and
  quoted strings, not inferred or converted numeric types. Long display
  cells and labels are explicitly marked clipped. Backend result truncation
  and returned row count are shown. No direct cell edit/copy-export feature.
  Controls and formatting characters are escaped on display.
- A single worker performs read operations off the Tk event thread; actions
  are disabled while busy. No simultaneous requests or hard cancel; closing
  is deferred until the in-flight bounded operation ends. Native source and
  process time budgets still apply. On failed reads clear prior result, report
  a fixed error code and guidance without raw exception details.

## Verification and limitations

Controller tests use the real SQLite service and negative/malformed responses.
A display-backed Tk smoke test exercises actual widgets under Xvfb on Linux
against both SQLite and PostgreSQL (the latter through the existing wire JAR).
Windows CI checks Python/Tk availability and controller tests; native Windows
display appearance and interactive UX are still unverified. Tk must be
installed separately on distributions that omit it. The preview is not a
hardened multi-tenant client or production deployment; use trusted sources,
synthetic data and the existing source allowlists. No standalone installer,
multiple saved connection profiles, AI panel, change approval or write UI.
No new server capabilities or protocol schema changes.

Related #55, parent Studio MVP #9. Model quality remains deferred in #24.
