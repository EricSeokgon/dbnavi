import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from dbnavi.cli import init_demo
from dbnavi.core import Service, SQLiteAdapter, VERSION

ROOT=Path(__file__).resolve().parents[1]
EXT=ROOT/'spec/extensions/query-explain'

class ExplainTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)/'demo.sqlite'
        init_demo(self.path)
        self.plan=json.loads((EXT/'sqlite.example.json').read_text())['params']
        self.service=Service(SQLiteAdapter(self.path,['customers','orders'],relational_read=True))

    def call(self,plan=None,method='query.explain',service=None):
        return (service or self.service).call({'version':VERSION,'request_id':'explain-test',
            'method':method,'params':self.plan if plan is None else plan})

    def test_capabilities_and_default_disabled(self):
        cap=self.service.adapter.capabilities()
        self.assertIn('query.explain',cap['operations'])
        self.assertIn('query-explain/0.1-draft',cap['profiles'])
        off=Service(SQLiteAdapter(self.path,['customers','orders']))
        self.assertNotIn('query.explain',off.adapter.capabilities()['operations'])
        self.assertEqual(self.call(service=off)['error']['code'],'METHOD_UNSUPPORTED')

    def test_plan_shape_and_no_result_rows(self):
        import jsonschema
        r=self.call();self.assertTrue(r['ok'],r)
        out=r['result']
        jsonschema.validate(json.loads((EXT/'sqlite.example.json').read_text()),
                            json.loads((EXT/'request.schema.json').read_text()))
        jsonschema.validate(out,json.loads((EXT/'result.schema.json').read_text()))
        self.assertEqual(out['row_count'],len(out['rows']))
        self.assertFalse(out['execution_performed'])
        self.assertFalse(out['analyze'])
        self.assertTrue(out['rows'])
        self.assertNotIn('Demo A',str(out))
        self.assertNotIn('20000',str(out))
        self.assertTrue(any('SCAN' in row[-1] or 'SEARCH' in row[-1] for row in out['rows']))

    def test_does_not_run_aggregate(self):
        # Actual grouped SUM fails our storage-class guard. Explain must succeed
        # without evaluating the underlying aggregate or returning table rows.
        with sqlite3.connect(self.path) as conn:
            conn.execute("UPDATE orders SET amount='not numeric' WHERE id=1")
        self.assertEqual(self.call(method='query.relational')['error']['code'],'QUERY_FAILED')
        r=self.call();self.assertTrue(r['ok'],r)
        self.assertNotIn('not numeric',str(r))

    def test_fk_and_permission_recheck(self):
        p=copy.deepcopy(self.plan)
        p['join']['pairs'][0]['from_column']='id'
        self.assertEqual(self.call(p)['error']['code'],'SQL_DENIED')
        self.service.adapter.allowed=frozenset(['orders'])
        self.assertEqual(self.call()['error']['code'],'OBJECT_NOT_FOUND')

    def test_analyze_and_raw_sql_rejected(self):
        for p in [{**self.plan,'analyze':True},{**self.plan,'sql':'DELETE FROM orders'},{**self.plan,'max_rows':False}]:
            self.assertEqual(self.call(p)['error']['code'],'INVALID_ARGUMENT')

    def test_query_row_limit_is_not_plan_line_limit(self):
        r=self.call({**self.plan,'max_rows':1})
        self.assertTrue(r['ok'],r)
        self.assertGreater(r['result']['row_count'],1)

    def test_plan_with_bound_predicate(self):
        p={**self.plan,'filters':[{'column':{'table':'customers','column':'name'},'op':'=','value':"x'; DROP TABLE orders; --"}]}
        r=self.call(p)
        self.assertTrue(r['ok'],r)
        self.assertFalse(r['result']['execution_performed'])
        self.assertTrue(self.call(method='query.relational')['ok'])
