# RFC-0001: Core interface and capability model
Status: Draft / implemented subset in SQLite PoC

## Decision
Define a language-neutral JSON operation contract independent from MCP and drivers. Publish versioned schemas, examples and conformance tests. Separate DBNavi specification version from MCP revision and adapter release versions. Start with capability discovery, list/describe metadata and bounded read queries.

## Alternatives
1. MCP-only server: simpler for LLM clients but couples the domain contract to one host transport.
2. GUI-first: immediate UI value but less reusable and makes security enforcement fragmented.
3. New wire protocol: unnecessary at this stage; MCP, REST, SDK and CLI can bind to the same model.

## Open questions
Multi-source identity; pagination; async cancellation; canonical logical types and large-value representation; schema revision; source/actor authorization; MCP structured error conventions; per-tenant resource controls.

## Acceptance
At least two databases must implement Core Read with the same contracts. An independent client must run conformance fixtures against both. No stable release until negative authorization tests and reproducible SDK integration pass.
