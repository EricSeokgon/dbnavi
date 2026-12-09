-- Admin setup ONLY in a new disposable dbnavi_test database after demo.sql.
-- psql ... -v writer_password='<disposable password>' -f java-core/sql/write-demo.sql
\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE dbnavi_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD :'writer_password';
CREATE SCHEMA dbnavi_write_demo;
REVOKE ALL ON SCHEMA dbnavi_write_demo FROM PUBLIC;
CREATE TABLE dbnavi_write_demo.write_items (
    id bigint PRIMARY KEY,
    label text NOT NULL,
    amount bigint NOT NULL CHECK (amount >= 0)
);
SELECT format('COMMENT ON TABLE dbnavi_write_demo.write_items IS %L','dbnavi-synthetic-write-v2:' || pg_catalog.gen_random_uuid()::text) \gexec
INSERT INTO dbnavi_write_demo.write_items VALUES (1,'Demo A',12000),(2,'Demo B',8000);
CREATE TABLE dbnavi_write_demo.dbnavi_write_receipts (
    plan_id text PRIMARY KEY,
    attempt_id text NOT NULL UNIQUE,
    plan_digest text NOT NULL,
    source_binding text NOT NULL,
    write_policy_fingerprint text NOT NULL
);
REVOKE ALL ON TABLE dbnavi_write_demo.write_items,dbnavi_write_demo.dbnavi_write_receipts FROM PUBLIC;
GRANT USAGE ON SCHEMA dbnavi_write_demo TO dbnavi_reader,dbnavi_writer;
GRANT SELECT ON dbnavi_write_demo.write_items TO dbnavi_reader,dbnavi_writer;
-- LOCK SHARE ROW EXCLUSIVE requires table-level UPDATE on PostgreSQL 16.
-- This is a disposable table. The application further restricts UPDATE to amount.
GRANT UPDATE ON dbnavi_write_demo.write_items TO dbnavi_writer;
GRANT SELECT ON dbnavi_write_demo.dbnavi_write_receipts TO dbnavi_reader,dbnavi_writer;
GRANT INSERT ON dbnavi_write_demo.dbnavi_write_receipts TO dbnavi_writer;
ALTER ROLE dbnavi_writer SET default_transaction_read_only = on;
COMMIT;
