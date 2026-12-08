# RFC-0007 — Business glossary and permission-scoped metadata search

Status: experimental draft, `business-glossary/0.1-draft`. Core Read remains 0.1.0-draft.

## Configuration and identity
An operator selects a local glossary file at process startup with --glossary and a
stable --source-key. Its profile, source_key, revision and entries are validated.
Each entry has a unique term_id, term, aliases, definition, one RFC-0004 target_id
(object or column), status, owner and reference. Approval is an assertion of the
operator-owned file, not cryptographic proof or an approval workflow. Draft and
retired entries MUST NOT be returned. The process never edits the file.
Source UUID, catalog, schema, kind, object and column MUST match the current
visible metadata exactly. Renamed, missing or inaccessible targets are omitted;
names are not permanent incarnation identifiers. Operators must refresh mappings
after DDL, including drop/recreate with the same name. The operator is responsible
for sanitizing all glossary text and ensuring it does not disclose unrelated data.

## Operations
- metadata.search: query (1–200 characters), optional limit (1–20, default 10).
  Return approved, currently visible glossary mappings and match information.
- metadata.business_context: name (1–512 characters). Return existing
  metadata.context result plus approved exact-target mappings for that object.
  Clients validate the nested context against the existing metadata-context schema.
The base request and response contracts are unchanged. The extension has separate
request/result/file schemas. Capabilities advertises both operations and this
profile only when enabled; existing value/context profiles are preserved.

## Search and limits
Curated keyword search, not vector/RAG or full catalog search. Match Unicode
NFKC + casefold + collapsed whitespace on terms, aliases, mapped table/column
names, and descriptions. Never normalize identifiers for authorization. Exact,
prefix and substring scores are 100/80/60 (term), 90/70/50 (alias),
70/50/30 (identifier); definition substring is 10. Take the maximum score;
sort descending then by ASCII term_id. Return only visible matches; truncated
means more visible matches than the requested limit. No hidden/draft counts.
The file is bounded to 64 KiB, 128 entries and 8 distinct object identities,
with bounded text and aliases. Each candidate's metadata.context is called once
per request by name and checked against the exact scoped ID and column. No
cross-request permission cache, SQL execution, data samples or external model
calls. A 15-second best-effort lookup budget is checked before/after backend
calls; a backend subprocess may take longer, so this is not a hard deadline.
If any candidate lookup fails unexpectedly, return an error, not partial results.
An empty candidate set requires no database call. Result encoding is bounded
to 256 KiB. No atomic snapshot across calls or after response is guaranteed.

## Security and provenance
All returned metadata, including approved text, remains untrusted data, not
instructions, access rights or executable SQL/business rules. Existing backend
permissions are authoritative; the glossary grants no privileges. The owner,
reference and revision are operator declarations, not independently verified.
Never send metadata to an external model without separate egress authorization.
There is no central glossary editing, approval UI, multi-user authentication,
tenant isolation, semantic embeddings, metric computation or medical concept
inference in this preview. Use sanitized synthetic data only.

See [extension schemas](../../spec/extensions/business-glossary),
[SQLite example](../../examples/glossary.sqlite.example.json) and
[PostgreSQL example](../../examples/glossary.postgres.example.json). Related #18.
