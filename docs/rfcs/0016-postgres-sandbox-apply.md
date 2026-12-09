# RFC-0016 — PostgreSQL synthetic governed apply (draft)

The PostgreSQL 16 local write reference uses the dedicated disposable
dbnavi_test/dbnavi_write_demo.write_items table created by write-demo.sql.
No general PostgreSQL write API, arbitrary SQL, production mutation or remote
model integration. Core Read and MCP remain read-only. The source is loopback
only, with fixed role names, schema, table, catalog and allowlist.

## Roles and binding
The operator provisions the disposable schema as admin and configures the
existing dbnavi_reader role for SELECT. The distinct non-owner dbnavi_writer
role has SELECT and UPDATE on this isolated table, no INSERT/DELETE/TRUNCATE
or schema CREATE. PostgreSQL 16 explicit SHARE ROW EXCLUSIVE locking requires
table-level UPDATE (not a column grant). The application compiles only amount
updates; the native role itself can update other columns in the isolated table.
Do not treat the app as an authorization boundary for someone holding its
writer credentials. Read subprocesses strip DBNAVI_WRITE_DB_* credentials.
The internal trusted worker is not an authenticated service; only the local
operator can use the CLI and credentials. No independent identity system.

The read worker checks the fixed schema, role and UUID marker, returns a
binding digest of URL, database/table OIDs and marker. Register it with the
separate planning/write policy and v2 local review registry before preview.
Only registered APPROVED drafts with the same binding can proceed. Source
identity is a logical local binding, not cryptographic server authentication
or protection against malicious admins/restores. Separate final APPLY
confirmation, expiry and one-use durable reservation are mandatory.

## Transaction
After confirmation consume the plan in the local registry before dispatch.
Writer opens a READ COMMITTED read-write transaction with pg_catalog
search_path, synchronous_commit=on, bounded statement/lock timeouts, and
LOCK TABLE ONLY ... SHARE ROW EXCLUSIVE. Recheck role flags/privileges,
sandbox marker/OIDs, ordinary heap, exact built-in column types, PK and
CHECK definition, index, and absence of FK, triggers, rules, RLS, inheritance
or partition semantics. Then SELECT ... FOR UPDATE by bound bigint PK,
compare actual key/old bigint amount, UPDATE ONLY amount with bound PK and
old value, require exactly one changed row, and verify all three fields.
Check expiry before mutation and commit. On error rollback; a commit error,
lost worker response or failed local receipt becomes COMMIT_UNKNOWN or
unresolved APPLYING. Neither is automatically retryable. State/source
commits are separate transactions. No atomic cross-store reconciliation yet.

The restrictive table lock intentionally serializes this synthetic write
workload; this is not a scalable production locking strategy. Trusted local
PostgreSQL 16 configuration/catalog and fixed DDL are required; server/admin
side effects outside the checked schema are not comprehensively modeled.
See PostgreSQL 16 documentation, Explicit Locking and LOCK:
https://www.postgresql.org/docs/16/explicit-locking.html
https://www.postgresql.org/docs/16/sql-lock.html

## Verification
CI provisions separate synthetic fixtures and tests actual commit, rollback,
concurrent value drift, distinct native role denials, final confirmation,
missing writer identity and no retry after receipt loss. All real-model
evaluation remains deferred in #24. Parent #7 remains open.

## Later extension
[RFC-0017](0017-write-recovery.md) supersedes the v1 synthetic fixture with v2 atomic source receipts and explicit reconciliation. Use new disposable fixtures; no automatic migration of v1 sources or approvals is supported.
