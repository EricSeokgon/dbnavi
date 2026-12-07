import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from dbnavi.core import Service, SQLiteAdapter, VERSION
from dbnavi.cli import init_demo

ROOT=Path(__file__).resolve().parents[1]

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'demo.sqlite'
        init_demo(self.path)
        self.svc=Service(SQLiteAdapter(self.path,['customers','orders']))
    def tearDown(self): self.tmp.cleanup()
    def call(self, method, **params):
        return self.svc.call({'version':VERSION,'request_id':'unit-1','method':method,'params':params})
    def read(self, sql, **params): return self.call('query.read',sql=sql,**params)
    def assertError(self,response,code):
        self.assertFalse(response['ok'],response)
        self.assertEqual(response['error']['code'],code,response)
    def test_capabilities(self):
        r=self.call('capabilities.get')['result']; self.assertTrue(r['read_only']); self.assertFalse(r['write_supported']); self.assertEqual(len(r['operations']),4)
    def test_list(self):
        self.assertEqual([x['name'] for x in self.call('schema.list')['result']['objects']],['customers','orders'])
    def test_describe_relationship(self):
        r=self.call('schema.describe',name='orders')['result']; self.assertEqual(r['foreign_keys'][0]['to_table'],'customers'); self.assertEqual(r['columns'][0]['primary_key_position'],1)
    def test_private_metadata(self): self.assertError(self.call('schema.describe',name='private_notes'),'OBJECT_NOT_FOUND')
    def test_join_bound_parameter(self):
        req=json.loads((ROOT/'spec/examples/query.json').read_text())
        r=self.svc.call(req)['result']; self.assertEqual(r['rows'],[['Demo A',20000],['Demo B',15000]]); self.assertEqual(r['row_count'],2); self.assertFalse(r['truncated'])
    def test_cte_read(self): self.assertEqual(self.read('WITH c AS (SELECT id FROM customers) SELECT COUNT(*) FROM c')['result']['rows'],[[3]])
    def test_row_limit(self):
        r=self.read('SELECT id FROM customers ORDER BY id',max_rows=2)['result']; self.assertEqual(r['rows'],[[1],[2]]); self.assertTrue(r['truncated'])
        self.assertFalse(self.read('SELECT id FROM customers',max_rows=3)['result']['truncated'])
    def test_duplicate_aliases(self):
        r=self.read('SELECT 1 AS x, 2 AS x')['result']; self.assertEqual(r['columns'],[{'name':'x'},{'name':'x'}]); self.assertEqual(r['rows'],[[1,2]])
    def test_typed_values(self):
        r=self.read("SELECT 9223372036854775807, X'0102', NULL")['result']['rows'][0]; self.assertEqual(r,[{'type':'int64','value':'9223372036854775807'},{'type':'binary','encoding':'base64','value':'AQI='},None])
    def test_result_size(self):
        r=self.read("SELECT printf('%0300000d',1)")['result']; self.assertTrue(r['truncated']); self.assertEqual(r['rows'],[])
    def test_dml_denied(self):
        for sql in ["UPDATE customers SET status='DORMANT'",'DELETE FROM customers',"INSERT INTO customers VALUES (9,'x','x')",'WITH c AS (SELECT 1) DELETE FROM customers']:
            with self.subTest(sql=sql): self.assertError(self.read(sql),'SQL_DENIED')
        self.assertEqual(self.read('SELECT COUNT(*) FROM customers')['result']['rows'],[[3]])
    def test_ddl_denied(self):
        for sql in ['DROP TABLE customers','CREATE TABLE new_table(x)','CREATE TEMP TABLE temp_table(x)']:
            with self.subTest(sql=sql): self.assertError(self.read(sql),'SQL_DENIED')
    def test_private_data_denied(self):
        for sql in ['SELECT * FROM private_notes','SELECT * FROM main.sqlite_schema','SELECT * FROM pragma_table_info(\'private_notes\')']:
            with self.subTest(sql=sql): self.assertFalse(self.read(sql)['ok'])
    def test_pragma_attach_and_extension_denied(self):
        for sql in ['PRAGMA query_only=OFF','PRAGMA table_info(customers)',"ATTACH DATABASE ':memory:' AS other","SELECT load_extension('x')"]:
            with self.subTest(sql=sql): self.assertFalse(self.read(sql)['ok'])
    def test_multiple_statements(self): self.assertFalse(self.read('SELECT 1; DELETE FROM customers')['ok'])
    def test_parameter_not_sql(self):
        self.assertEqual(self.read('SELECT name FROM customers WHERE name=?',parameters=["x' OR 1=1 --"])['result']['rows'],[])
    def test_invalid_limits(self):
        for kwargs in [{'max_rows':0},{'max_rows':True},{'timeout_ms':99999},{'parameters':{}},{'parameters':[float('inf')]},{'parameters':[2**70]},{'unknown':1}]:
            with self.subTest(kwargs=kwargs): self.assertError(self.read('SELECT 1',**kwargs),'INVALID_ARGUMENT')
    def test_method_and_version(self):
        self.assertError(self.call('change.apply'),'METHOD_UNSUPPORTED'); self.assertError(self.svc.call({'version':'99','request_id':'x','method':'schema.list','params':{}}),'VERSION_UNSUPPORTED')
    def test_unknown_parameter(self): self.assertError(self.call('schema.list',source_id='untrusted'),'INVALID_ARGUMENT')
    def test_timeout(self):
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute('CREATE TABLE big(n INTEGER)'); c.executemany('INSERT INTO big VALUES (?)',[(i,) for i in range(1500)])
        svc=Service(SQLiteAdapter(self.path,['big']))
        r=svc.call({'version':VERSION,'request_id':'timeout','method':'query.read','params':{'sql':'SELECT SUM(a.n*b.n*c.n) FROM big a,big b,big c','timeout_ms':5}})
        self.assertError(r,'QUERY_TIMEOUT')
    def test_cli_roundtrip(self):
        r=subprocess.run([sys.executable,'-m','dbnavi','call','--db',str(self.path),'--allow-table','customers','--allow-table','orders','--request',str(ROOT/'spec/examples/query.json')],capture_output=True,text=True,cwd=ROOT)
        self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout)['result']['rows'][0],['Demo A',20000])
    def test_demo_cannot_overwrite(self):
        with self.assertRaises(FileExistsError): init_demo(self.path)
    def test_unavailable_source(self):
        svc=Service(SQLiteAdapter(self.path.with_name('missing.db'),['customers']))
        r=svc.call({'version':VERSION,'request_id':'missing','method':'schema.list','params':{}}); self.assertError(r,'SOURCE_UNAVAILABLE'); self.assertFalse(self.path.with_name('missing.db').exists())
    def test_views_excluded(self):
        with closing(sqlite3.connect(self.path)) as c,c: c.execute('CREATE VIEW unsafe_view AS SELECT * FROM private_notes')
        svc=Service(SQLiteAdapter(self.path,['unsafe_view']))
        self.assertEqual(svc.adapter.list_objects()['objects'],[])
        self.assertError(svc.call({'version':VERSION,'request_id':'view','method':'query.read','params':{'sql':'SELECT * FROM unsafe_view'}}),'SQL_DENIED')
    def test_schema_fixtures(self):
        try: import jsonschema
        except ImportError: self.skipTest('Install .[test] for JSON Schema validation')
        req_schema=json.loads((ROOT/'spec/request.schema.json').read_text()); res_schema=json.loads((ROOT/'spec/response.schema.json').read_text())
        for p in (ROOT/'spec/examples').glob('*.json'):
            with self.subTest(p=p.name):
                req=json.loads(p.read_text()); jsonschema.validate(req,req_schema); resp=self.svc.call(req); self.assertTrue(resp['ok']); jsonschema.validate(resp,res_schema)
        jsonschema.validate(self.read('DELETE FROM customers'),res_schema)
        with self.assertRaises(jsonschema.ValidationError): jsonschema.validate({'version':VERSION,'request_id':'bad','method':'schema.list','params':{'x':1}},req_schema)

if __name__=='__main__': unittest.main()
