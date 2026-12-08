# RFC-0011 — Local query history and privacy-minimized audit (draft)

Profile label: local-audit/0.1-draft. This is an opt-in host application contract,
not a new Core Read operation or a native database audit facility.

## Storage and scope
The operator explicitly creates a separate local SQLite audit file with
`dbnavi init-audit --audit-db PATH`. Initialization MUST NOT overwrite an existing
file. The CLI refuses the same SQLite file as data source and audit store,
including hard links. The operator owns path selection and directory permissions;
the POSIX creation mode is 0600 (Windows ACLs are inherited). Use a trusted,
private directory. Do not use sensitive production data in this preview.

`--audit-db` enables the Python host wrapper for call, ask and mcp-serve.
SDK callers can explicitly wrap a service. Only query.read, query.relational,
query.explain and a valid local AI review decision are covered. Direct Java
or native calls outside the wrapper, metadata/model calls, transport parsing
failures, and other clients are not logged. No audit paths or history reads
are exposed to agents through the Core Read or MCP interface.

## Privacy-minimized record
Store a generated internal event UUID, sequence, fixed operation and transport,
local review state, UTC start/finish, lifecycle status, elapsed host milliseconds,
bounded returned output count/truncation and fixed error code. For explain,
output count counts plan lines. SQL, parameters, questions, results, model
output, raw request IDs, descriptions, credentials, connection settings,
arbitrary errors, and user-provided actor identifiers MUST NOT be persisted.
Counts and timing are operational metadata and can themselves be sensitive.
Review confirmed means the local prompt received EXECUTE; it does not identify
or authenticate a person. Direct API/MCP reads use not_recorded, not approved.

## Lifecycle and failure semantics
Commit a started record before dispatch. If start cannot be committed, do not
dispatch. A confirmed review uses that same record; cancellation records
cancelled without dispatch. On response update the same record to succeeded,
denied, failed, cancelled or unknown. An unexpected backend exception means
unknown, not proven non-execution. If completion fails, withhold the response
and return an error indicating the query may have completed. A started record
after interruption/crash can mean not dispatched or completion unknown; never
assume execution or success. No automatic retries. Timing covers the host
attempt, not database-only runtime. Audit and source operations are not one
atomic distributed transaction.

## History and limitations
`dbnavi history --audit-db PATH --limit 20` reads up to 100 latest records by
sequence using a read-only connection. See history.schema.json. The store
checks its application/schema version and fixed table definition, uses
short transactions and an approximately 64 MiB SQLite page cap for new
writes. The cap excludes temporary/journal files; no hard disk quota or
automatic purge. When full/unavailable, enabled audit fails closed. Operators
must separately archive/rotate and secure the file. This local history is
mutable by someone with filesystem access; it is not cryptographically signed,
tamper-evident, centralized, an identity system, or compliance certification.
It is not a replacement for database-native auditing, egress controls,
access-control logs, or enterprise retention policies. Related #31.
