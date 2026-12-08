-- Run as admin only against a NEW disposable database. Not production migration SQL.
-- psql -v ON_ERROR_STOP=1 -v demo_password='<disposable password>' -f java-core/sql/demo.sql
\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE dbnavi_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD :'demo_password';
CREATE SCHEMA dbnavi_demo;
REVOKE ALL ON SCHEMA dbnavi_demo FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SELECT format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC',current_database()) \gexec
GRANT USAGE ON SCHEMA dbnavi_demo TO dbnavi_reader;
CREATE TABLE dbnavi_demo.customers (id bigint PRIMARY KEY, name text NOT NULL);
COMMENT ON TABLE dbnavi_demo.customers IS 'Customer demo table';
COMMENT ON COLUMN dbnavi_demo.customers.name IS 'Synthetic customer name';
INSERT INTO dbnavi_demo.customers VALUES (1,'Demo A'),(2,'Demo B');
CREATE TABLE dbnavi_demo.orders (id bigint PRIMARY KEY, customer_id bigint NOT NULL REFERENCES dbnavi_demo.customers(id), amount bigint NOT NULL);
INSERT INTO dbnavi_demo.orders VALUES (1,1,20000),(2,2,15000),(3,1,9007199254740993);
CREATE TABLE dbnavi_demo.hidden (secret text);
INSERT INTO dbnavi_demo.hidden VALUES ('synthetic private value');
CREATE TABLE dbnavi_demo.extra_visible (id bigint);
GRANT SELECT ON dbnavi_demo.customers,dbnavi_demo.orders,dbnavi_demo.extra_visible TO dbnavi_reader;
-- FK fixtures: visible composite, denied target, outside allowlist, cross-schema homonym.
CREATE TABLE dbnavi_demo.fk_parent (a bigint,b bigint,PRIMARY KEY(b,a));
CREATE TABLE dbnavi_demo.fk_denied_parent (id bigint PRIMARY KEY);
CREATE TABLE dbnavi_demo.fk_extra_parent (id bigint PRIMARY KEY);
CREATE SCHEMA fk_external;
REVOKE ALL ON SCHEMA fk_external FROM PUBLIC;
GRANT USAGE ON SCHEMA fk_external TO dbnavi_reader;
CREATE TABLE fk_external.fk_parent (a bigint,b bigint,PRIMARY KEY(a,b));
CREATE TABLE dbnavi_demo.fk_child (
    x bigint, y bigint, customer_id bigint, hidden_id bigint, extra_id bigint,
    external_a bigint, external_b bigint,
    CONSTRAINT pair_fk FOREIGN KEY (x,y) REFERENCES dbnavi_demo.fk_parent(b,a),
    CONSTRAINT customer_fk FOREIGN KEY (customer_id) REFERENCES dbnavi_demo.customers(id),
    CONSTRAINT denied_fk FOREIGN KEY (hidden_id) REFERENCES dbnavi_demo.fk_denied_parent(id),
    CONSTRAINT extra_fk FOREIGN KEY (extra_id) REFERENCES dbnavi_demo.fk_extra_parent(id),
    CONSTRAINT external_fk FOREIGN KEY (external_a,external_b) REFERENCES fk_external.fk_parent(a,b)
);
GRANT SELECT ON dbnavi_demo.fk_parent,dbnavi_demo.fk_child,dbnavi_demo.fk_extra_parent,fk_external.fk_parent TO dbnavi_reader;
-- Exact-value fixtures (synthetic). Typed values remain opt-in and projection-only.
CREATE TABLE dbnavi_demo.canonical_demo (
    id bigint PRIMARY KEY, amount numeric(30,10), day date, clock time(6),
    local_ts timestamp(6), instant timestamptz(6), raw_json json, normalized_json jsonb,
    unsupported interval
);
INSERT INTO dbnavi_demo.canonical_demo VALUES
 (1,12345678901234567890.1234567890,'2024-02-29','23:59:59.123456',
  '2026-12-08 12:34:56.123456','2026-12-08 12:34:56.123456+09',
  '{"a":900719925474099312345,"a":null}','null','1 day'),
 (2,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),
 (3,'NaN','infinity','24:00:00','infinity','infinity',NULL,NULL,NULL);
GRANT SELECT ON dbnavi_demo.canonical_demo TO dbnavi_reader;
ALTER ROLE dbnavi_reader SET default_transaction_read_only = on;
COMMIT;
