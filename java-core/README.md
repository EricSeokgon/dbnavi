# DBNavi Java Core (M1 experimental)

Java 21, JDBC SPI, shared Core Read envelope version `0.1.0-draft`. No runtime dependencies for local contract tests. PostgreSQL integration requires a PostgreSQL JDBC driver (provided by the operator) and a disposable local PostgreSQL instance. Not certified, not production-ready. The Java interface accepts maps and UTF-8 JSON via `WireMain`; the common Python CLI and optional MCP bridge can route requests to this Java process. The v0.3.0-alpha.1 baseline passed live PostgreSQL and MCP verification; alpha.2 adds separate FK integration checks.

## Build and local tests

Linux/macOS:

```bash
bash java-core/build.sh
```

Windows PowerShell (from repository root):

```powershell
New-Item -ItemType Directory -Force java-core/out | Out-Null
$src = Get-ChildItem java-core/src -Recurse -Filter *.java | ForEach-Object { $_.FullName }
javac --release 21 -d java-core/out $src
java -cp java-core/out io.dbnavi.CoreTest
```

## Operator-controlled PostgreSQL adapter

Use a fresh disposable local database only. The demo SQL creates a new dedicated role and schema and changes PUBLIC privileges in that database; never run against an existing production database. Use the official pgJDBC driver from https://jdbc.postgresql.org/ or your package manager. Do not copy proprietary drivers or credentials into the repository.

```bash
# Set test connection values for a newly provisioned database.
export DBNAVI_JDBC_URL=jdbc:postgresql://127.0.0.1:5432/dbnavi_test
export DBNAVI_DB_USER=dbnavi_reader
export DBNAVI_DB_SCHEMA=dbnavi_demo
export DBNAVI_ALLOWED_TABLES=customers,orders
export PGJDBC_JAR=/usr/share/java/postgresql.jar
# Set DBNAVI_DB_PASSWORD locally (never commit it), then provision as admin:
psql -h 127.0.0.1 -U postgres -d dbnavi_test -v demo_password="$DBNAVI_DB_PASSWORD" -f java-core/sql/demo.sql
bash java-core/build.sh --integration
```

The factory only supports loopback JDBC URLs for this demo; a trusted operator can supply a connection factory using an appropriately configured JDBC DataSource for future deployment. The driver and server versions in the integration workflow must be recorded after successful CI. The CI password values are disposable fixtures only, not production credentials.

### Java API

```java
var service = new io.dbnavi.ReadService(io.dbnavi.PostgresAdapter.fromEnvironment());
var result = service.call(java.util.Map.of(
    "version", "0.1.0-draft",
    "request_id", "req-1",
    "method", "query.read",
    "params", java.util.Map.of(
        "sql", "SELECT id, name FROM customers WHERE id >= ? ORDER BY id",
        "parameters", java.util.List.of(1),
        "max_rows", 10,
        "timeout_ms", 1500)));
System.out.println(result); // Java Map, not serialized JSON
```

### Restricted SELECT profile

- One allowlisted ordinary table in one configured schema; no views, partitions, joins, CTE, subqueries, user functions, raw literals, comments, explicit LIMIT, or chained statements.
- Projection: `*`, a comma-separated list of column names, or `COUNT(*)`. Comparisons (`=`, `<>`, `<`, `>`, `<=`, `>=`) use bound placeholders and `AND`. Optional single-column ordering.
- Uses schema-qualified SQL reconstructed from validated identifiers and `LIMIT max_rows + 1`. Unrecognized syntax fails closed; identifier syntax is intentionally limited to lowercase ASCII configuration names. In SQL, unquoted identifiers fold to lowercase.
- Supports PostgreSQL built-in boolean, int2/int4/int8, float4/float8, text/varchar/bpchar and bytea. Unsupported projected/filter/order types fail closed; decimal/date/time and complex types are deferred. Declared FK discovery supports visible same-schema ordinary tables, including paired composite key positions. It does not expose hidden or cross-schema targets. No inference from an empty FK list.
- Uses a dedicated non-owner, non-superuser role, a read-only transaction, local statement/lock timeouts, and a result-content budget. Database role permissions remain necessary. Timeouts are best effort, not an end-to-end process deadline. Neither row nor encoded result limits guarantee a heap or network bound. Use trusted schema objects only, not arbitrary untrusted databases or schemas. No authentication, central auditing, masking, column grants, model egress, or data writes.

## Test status

The v0.3.0-alpha.1 baseline passed Java and PostgreSQL live tests in GitHub Actions. The alpha.2 fixtures add declared FK, composite ordering and hidden-target tests. Inspect the current commit's CI before claiming verification.

## JSON wire / unified CLI

Build the executable wire JAR with `bash java-core/build-wire.sh` or `powershell -File java-core/build-wire.ps1`. The operator sets the PostgreSQL environment variables above. A trusted driver JAR is required for DB reads.

```sh
python -m dbnavi call --engine jdbc --jdbc-jar java-core/build/dbnavi-wire.jar --pgjdbc-jar "$PGJDBC_JAR" --request spec/examples/capabilities.json
```

Use `mcp-serve` in place of `call` and omit `--request` for the optional stdio MCP bridge. Each request starts a JVM; no pooling, daemon or network service. See RFC-0003 and preview report.

## Optional exact value projections (alpha.3)
For a disposable database only, add `canonical_demo` to the operator table allowlist
and set `DBNAVI_CANONICAL_VALUES=1`. See [RFC-0006](../docs/rfcs/0006-canonical-values.md).
The default remains off. NUMERIC, DATE, TIME, TIMESTAMP, TIMESTAMPTZ and JSON/JSONB
are newly accepted for projection only; comparison and ordering restrictions remain.
The reference uses pgJDBC textual results, ISO YMD and UTC. The build runs shared
Java/Python value vectors and CI exercises real PostgreSQL and MCP result transport.
