# Local test report

- Environment: Python 3.13.5, local SQLite, jsonschema available; MCP SDK not installed.
- Command: `python -m unittest discover -s tests -v`
- Result: 25 test cases passed; no skips or failures on final run. See `test-output.txt`.
- Coverage: capability discovery, metadata and FK, JOIN/CTE, binding, row/size limits, typed values, denied DML/DDL, denied private tables/metadata, PRAGMA/ATTACH/extensions, multiple statements, invalid inputs, version handling, timeout, CLI, non-overwrite, missing DB, view policy and envelope schemas.
- Initial test run found 3 failures from overly restrictive SQLite authorizer handling of implicit empty-column reads and CTE origins. Fixed by preserving explicit table allowlist while accepting the SQLite callbacks, with a read transaction snapshot; reran full suite successfully.
- Not tested: PostgreSQL/JDBC, other SQLite versions/OS environments, live MCP transport, production resource exhaustion or penetration testing. Passing local tests is not certification or a security guarantee.
