# RFC-0003 — Local JSON wire binding (draft)

Status: experimental. Contract: `0.1.0-draft`; software: `0.2.0-alpha.1`.

The core contract does not define a network protocol or replace MCP. This binding provides a local process interoperability boundary for SDKs, CLI clients and the MCP adapter. A trusted operator chooses source, executable and classpath out of band. The agent MUST NOT select arbitrary file paths, JDBC URLs, credentials or executable commands.

## Framing and validation

- Exactly one UTF-8 JSON document from stdin until EOF, optional UTF-8 BOM. Exactly one response document on stdout, terminated by newline. No log output on stdout. The Python CLI also accepts a local request file. Process exit codes are binding-specific; inspect `ok` in the envelope.
- Reject duplicate object keys at any depth, malformed UTF-8, unpaired UTF-16 surrogates in escapes, trailing documents, non-finite numbers and numbers outside the supported signed int64 / finite binary64 range. Number token length at most 128 characters. Floating-point underflow/rounding follows runtime binary64 conversion; precision beyond binary64 is not guaranteed.
- Request limit: 512 KiB. Response limit: 1 MiB before trailing newline. Maximum parsed value depth: 32 with root at depth 0. These are encoded-size limits, not hard process resource limits.
- Limit fields use integer JSON tokens (not `1.0`, exponent tokens or booleans). `request_id` is echoed for well-formed requests with a valid ID; an undecodable document returns null ID. DB SQL semantics depend on the advertised adapter profile.
- Child process output is treated as a response only if its envelope, version, ID, boolean status and success/error shape are valid. Child stderr is not returned to the caller. Python bridge process deadline is 20 seconds, independent of DB query timeout; this is best effort and starts after process creation. One JVM per request, no connection pooling in this preview.

## MCP binding

Use official SDK v2 with stdio. Four read tools map to `capabilities.get`, `schema.list`, `schema.describe`, `query.read`. MCP protocol success does not mean database operation success: clients MUST inspect the returned DBNavi `ok` and error code. No credential configuration tools or write tools. The shared Python bridge accepts a service implementing `call(request)`; it can delegate to SQLite or the JVM. No model is called by the engine itself.

## Conformance

Local tests cover codecs, shared capabilities, request/error schemas, selected policy denials and actual JVM subprocess invocation without a database connection. This is partial contract conformance, not PostgreSQL interoperability certification. CI must additionally exercise a real disposable PostgreSQL instance, its SELECT-only role, and official MCP SDK stdio client. Before public v1 review the experimental Java codec, harden resource bounds and add result schemas and adversarial cross-runtime fixtures. Reference: https://py.sdk.modelcontextprotocol.io/run/ and https://py.sdk.modelcontextprotocol.io/client/ .
