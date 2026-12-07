# Initial issue backlog (draft; not created in GitHub)

| Priority | Issue title | Acceptance criteria |
|---|---|---|
| P0 | M1: Verify PostgreSQL integration on CI | JDBC connectivity, metadata, bounded parameterized queries, read-only role, negative tests pass on actual PostgreSQL; record versions and logs. |
| P0 | M1: Review implemented Java JSON transport | Local implementation and 20 new Python tests + 21 Java checks added; review parser and run actual PostgreSQL JSON conformance in CI. |
| P0 | M1: Verify live MCP interoperability | Test official SDK/host version, discovery/read calls, invalid requests and policy denial; no write operations exposed. |
| P0 | M1: Harden JDBC execution policy | Independently verify read-only role, trusted schema assumptions, timeout and result limits, schema race behavior and denied operations. |
| P1 | RFC: Canonical data types and object IDs | Decimal/time/complex encodings, namespace and catalog IDs, versioning and cross-runtime test vectors. |
| P1 | Implement PostgreSQL foreign key metadata | Declared FK semantics and metadata visibility rules; tests for composite keys and invisible targets. |
| P1 | Design governed write protocol v0.2 | Approval is external to agent; bind approval to exact change, replay protection, atomic commit and audit handling. |
| P2 | JDBC adapter for Denodo and Trino | Implement capability discovery, read security and dialect-specific conformance; use licensed driver obtained by operator. |
| P2 | Studio MVP | Connection explorer, SQL editor, result grid and AI panel, leveraging validated interface rather than direct unrestricted DB access. |
| P1 | Brand and open-source governance | Name/package/trademark review, licensing review, RFC process, disclosure channel and contributor guidance. |
