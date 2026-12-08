# DBNavi (working name)

**One Interface. Any Database. Any AI.**

[![Source version](https://img.shields.io/badge/source-v0.2.0--alpha.1-blue)](VERSION) [![Core Read specification](https://img.shields.io/badge/spec-0.1.0--draft-informational)](spec/README.md)

**Source version: `v0.2.0-alpha.1`** · **Specification: `0.1.0-draft`**

[Development branch version](https://github.com/EricSeokgon/dbnavi/blob/develop/VERSION) · [Changelog](CHANGELOG.md) · [Releases](https://github.com/EricSeokgon/dbnavi/releases) · [Tags](https://github.com/EricSeokgon/dbnavi/tags) · [Version policy](docs/VERSIONING.md)

Source snapshot on `main` — not necessarily a published release.

An open-source project aiming to define a vendor-neutral interface for AI agents to understand and safely operate databases. DBNavi is an experimental proposal, not an approved industry standard. This alpha contains the draft specification, a runnable restricted SQLite reference, and an experimental Java 21/PostgreSQL JDBC adapter. PostgreSQL integration is pending verification. [한국어 문서](README.ko.md).

## What is in this source snapshot?

- New in v0.2.0-alpha.1: Java JSON wire binding, unified CLI and optional MCP backend routing, cross-runtime contract tests. See [preview report](docs/V020_REPORT.ko.md) and [wire RFC](docs/rfcs/0003-json-wire.md).

- Core Read contract `0.1.0-draft`: capability discovery, schema listing, table metadata and bounded parameterized queries.
- Machine-readable request/response envelope schemas, examples and conformance fixtures.
- SQLite adapter, JSON CLI, and an optional MCP SDK v2 bridge (source only; host interoperability not tested).
- Governed Write RFC (design only; all writes disabled in the reference).
- Java 21 Core Read API, restricted PostgreSQL SELECT compiler, JDBC adapter and disposable-database integration test source. [Java module](java-core/README.md).

## Quick start (Python 3.11+, no runtime dependencies for CLI)

Clone the repository or extract an archive. Run from the repository root:

```sh
python -m dbnavi --version
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/capabilities.json
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/query.json
python -m unittest discover -s tests -v
```

The demo database contains synthetic data only. The init command refuses to overwrite an existing file. Example result rows: `[ ["Demo A", 20000], ["Demo B", 15000] ]`.

Install the optional test dependency to validate JSON envelopes: `python -m pip install -e '.[test]'` (on Windows PowerShell use `python -m pip install -e ".[test]"`).

## Optional MCP bridge (unverified integration)

In a virtual environment, install `python -m pip install -e ".[mcp]"`. The bridge uses the official Python MCP SDK v2 (`MCPServer`) and exposes four read-only tools via stdio. See `examples/mcp-config.example.json`; replace the executable and DB path with absolute local paths. Run the command `python -m dbnavi mcp-serve --db demo.sqlite --allow-table customers --allow-table orders` through a compatible host. No HTTP listener, no write tools, no model API key. MCP SDK availability and live integration must be verified separately; the test environment had no SDK installed.

## Specifications and governance

- [Draft specification](spec/README.md)
- [Project charter (Korean)](docs/CHARTER.ko.md)
- [RFC-0001: Core interface](docs/rfcs/0001-core-interface.md)
- [RFC-0002: Governed changes](docs/rfcs/0002-governed-write.md)
- [Roadmap](docs/ROADMAP.ko.md)
- [Test report](docs/TEST_REPORT.md)
- [Security](SECURITY.md)

## Safety and current limitations

Only use a trusted operator-owned, synthetic/pre-sanitized local file. No authentication, column masking, central audit, production workload guarantees, LLM access, arbitrary file selection through tools, verified PostgreSQL integration, GUI or data writes. OS isolation and least privilege remain necessary. See SECURITY.md. The name and distribution rights must be verified before publishing. Apache-2.0 is the proposed initial license; the license text is included. The source is published on GitHub; source publication is not a package release.

## v0.2.0-alpha.1 / publishing

The draft specification remains `0.1.0-draft`. This is not a full M1 release or a conformance claim. The Java API accepts maps and the new one-document JSON subprocess binding. The shared Python CLI and MCP bridge can select JDBC; live MCP and PostgreSQL checks remain pending. See [M1 report](docs/M1_REPORT.ko.md), [initial issues](docs/INITIAL_ISSUES.md), and [publishing instructions (Korean)](docs/PUBLISH.ko.md).
