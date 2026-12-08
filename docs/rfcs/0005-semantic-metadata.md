# RFC-0005 — Semantic Metadata Context

Status: Draft / opt-in Python gateway reference. Profile: metadata-context/0.1-draft.

## Contract
Clients discover the extension through capabilities.get (operations includes metadata.context
and profiles includes the profile identifier). Existing Core Read implementations and its
request schema stay unchanged. An optional extension-specific request schema defines
metadata.context with exactly one parameter: name. Its response uses the existing envelope;
the success result has its own JSON Schema. Unsupported implementations return METHOD_UNSUPPORTED.
The extension is configured with a stable source UUID by the operator, not an AI agent.
For this preview, the backend's existing single catalog/schema and allowlist determine the scope.

## Semantics and trust
Reuse schema.describe for authorization and metadata; do not issue query.read, sample data,
fetch external metadata, or infer sensitivity. Expose the object, ordered columns, declared native
types, conservative type hints, nullable/PK metadata and descriptions with provenance.
Descriptions are untrusted data, never instructions. Sensitivity is always unknown until a
separate governed classification contract exists. SQLite and PostgreSQL expose visible declared
edges only; one entry per column with constraint_id and zero-based position scoped to the source object.
An implicit SQLite target column is null, not guessed. PostgreSQL pairs conkey and confkey
by ordinal, uses a catalog constraint OID as a local grouping key, and exposes only same-schema
ordinary-table targets with table SELECT privilege and explicit operator allowlisting. An OID
is not a permanent constraint incarnation identifier. The grouping represents the declaration,
not proof of enforced or validated data integrity. Cross-schema and unsupported targets are
excluded. unsupported is different from visible_declared_only with an empty edge list; neither
implies the absence of hidden relationships.
No atomic snapshot across metadata calls is promised. Object IDs follow RFC-0004.

## Limits and transport
Keep existing backend access control; invalid params fail closed; bound the encoded metadata
result to the existing MAX_RESULT_BYTES. No new database privileges are needed. MCP stdio exposes
db_metadata_context only when the operator enables the profile. CLI and Python SDK use the same
request contract; Java Wire itself remains Core Read. No write operation is introduced.

## Future work
Curated business glossary, owner-approved descriptions, classification policy, search,
cross-catalog relations, stable incarnation IDs, metadata refresh, and richer type/value
conformance are separate future extensions. Do not claim those capabilities in this draft.
