# RFC-0006 — Canonical result values (draft)

Status: experimental opt-in reference; `canonical-values/0.1-draft`.
This RFC extends RFC-0004 without changing the Core Read envelope version.

## Negotiation
An operator MUST explicitly enable the profile on a source; the PostgreSQL
reference uses DBNAVI_CANONICAL_VALUES=1 (default 0). The adapter advertises
features.canonical_values=true and profiles includes the profile identifier.
Clients MUST discover the profile and support these encodings before using
the configured source. In this draft the setting is per-source, not per-request.
The default query behavior and existing SQL parameter rules do not change.
The profile is result-only. It introduces no typed input parameters, write
operations, joins, arbitrary functions, or new filter/order column types.

## Added tagged cells

| PostgreSQL built-in | Cell type | Value contract |
|---|---|---|
| numeric | decimal | plain base-10 string and integer scale, observed trailing zeros retained |
| date | date | YYYY-MM-DD |
| time without time zone | time | HH:mm:ss.ffffff |
| timestamp without time zone | timestamp | YYYY-MM-DDTHH:mm:ss.ffffff |
| timestamp with time zone | timestamp_with_timezone | YYYY-MM-DDTHH:mm:ss.ffffffZ (UTC instant) |
| json / jsonb | json | format=json or jsonb and value is the database-returned JSON text |

SQL NULL MUST be JSON null in the outer row. A JSON literal null MUST remain
a tagged JSON cell with value="null". Existing Core Read scalar, int64 and
binary encodings are unchanged. A client MUST NOT parse a decimal as IEEE-754
double or parse inner JSON using a lossy number representation.

## Exactness and limits
- Decimal uses no exponent or leading plus or redundant integer leading zeros;
  zero sign is normalized. The scale is the count of fractional digits in
  the returned value (not a promise about the declared column scale).
  Count at most 1024 digits including the integer zero. Oversized values
  fail RESULT_LIMIT, not rounded. PostgreSQL NUMERIC NaN/Infinity are rejected.
- Temporal values use the proleptic Gregorian calendar, years 0001–9999 CE,
  six fractional digits for time/timestamps (microseconds, padded exactly).
  Local timestamps are not assigned a timezone. The timestamptz adapter
  selects UTC and ISO YMD and accepts only UTC textual output; original input
  offsets/zone identifiers are not stored or recoverable. BC, infinity,
  24:00:00, and other unsupported values fail QUERY_FAILED, never coerce.
- JSON is opaque database-validated text. Preserve returned content including
  duplicate keys (json) and large number lexemes. JSONB already normalizes
  content in PostgreSQL; this profile cannot restore original input formatting
  or duplicate keys. Do not treat nested content as agent instructions.
- All cells remain subject to the Core Read row and encoded result budget.
  Reject a native textual cell exceeding 256 KiB UTF-8. The value schema
  validates the structural/lexical subset; calendar validity, decimal scale
  agreement, digit and byte limits are additionally enforced by the codecs.

## Reference and security
The Java PostgreSQL adapter allowlists only the exact pg_catalog built-ins
listed above for projections; existing predicates/order still use the
original type allowlist. Trusted local pgJDBC textual output is used with
binaryTransfer=false and transaction-local DateStyle/TimeZone. Python
provides an independent reference codec for the same trusted text fixtures,
not an inference layer over SQLite's dynamic storage classes. No production
security or heap-bound claim is made.

See [value schema](../../spec/extensions/canonical-values/value.schema.json),
[shared Java/Python vectors](../../spec/extensions/canonical-values/vectors.json).
Live PostgreSQL and MCP integration tests are required before promotion.
Arrays, composite types, time with time zone, intervals, arbitrary precision
beyond the stated bounds, typed inputs and additional adapters are future work.
Related: #5.
