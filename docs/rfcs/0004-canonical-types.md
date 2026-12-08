# RFC-0004 — Canonical type vocabulary and scoped object identity

Status: Draft. This RFC is not an approved standard. Core Read v0.1.0-draft remains unchanged.

## Object identity
For metadata-context/0.1-draft, an object ID MUST be a JSON array
`[source_key, catalog, schema, kind, name]`. A column ID MUST append the exact column name.
The operator allocates a stable non-nil canonical lowercase UUID as source_key for each
logical source. Catalog and schema MAY be null when absent; all other segments are
nonempty strings without NUL. Compare arrays segment by segment, preserving case and
Unicode without normalization; null is distinct from an empty or literal string.
These IDs are scoped names, not permanent incarnation IDs: a rename or a drop/recreate
requires a metadata refresh; an old name MUST NOT authorize writes. They contain no
credentials or connection URLs. No source key is accepted from an agent request.

## Type metadata
Preserve native_type exactly as returned by the adapter. A type_hint consists of family,
basis, and runtime_type_guaranteed=false in this profile. See the metadata context schema.
SQLite uses documented affinity precedence, not rigid typing. PostgreSQL uses conservative
built-in native declaration hints; unknown/custom/array types remain unknown in this prototype.
A type hint does not advertise SQL execution support. No value is converted by this profile.

## Initial value proposal (see RFC-0006 for the implemented subset)
The current Core Read wire encodings continue unchanged. The following are candidates
for a future versioned, negotiated value encoding profile:
- int64: existing tagged base-10 integer strings beyond JSON safe integer range.
- decimal: tagged canonical decimal string plus explicit scale; no floating-point rounding;
  define canonical sign, zero, exponent and negative scale in later revisions.
- time/date/timestamp: tagged ISO 8601 strings; distinguish local timestamps and offset-bearing
  timestamps, preserve precision, and define offsets separately from region identifiers.
- binary: existing base64 tagged envelope.
- JSON/array/struct: tagged values with explicit element type and null semantics; distinguish
  SQL NULL from JSON null and preserve key order only where the native type requires it.

These were design proposals. [RFC-0006](0006-canonical-values.md) now defines a limited opt-in result codec for decimal, date, local time, timestamps and JSON. Complex structured types and typed inputs remain proposals.
A future RFC must define full lexical rules, exact overflow/precision behavior and
cross-runtime vectors for decimals, temporal and complex values before enabling the profile.

Related issue: #5.
