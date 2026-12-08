import copy
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock,patch
from dbnavi.agent import QueryAgent,review_execute
from dbnavi.cli import init_demo
from dbnavi.core import Service,SQLiteAdapter,VERSION,NaviError

ROOT=Path(__file__).resolve().parents[1]
EXAMPLE=ROOT/'spec/extensions/relational-read/sqlite.example.json'

class Terminal(io.StringIO):
    def isatty(self): return True

class RelationalTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.path=Path(td.name)/'demo.sqlite';init_demo(self.path)
        self.svc=Service(SQLiteAdapter(self.path,['customers','orders'],relational_read=True))
        self.plan=json.loads(EXAMPLE.read_text())['params']

    def call(self,plan=None,service=None):
        return (service or self.svc).call({'version':VERSION,'request_id':'relational-test','method':'query.relational','params':self.plan if plan is None else plan})

    def test_opt_in(self):
        off=Service(SQLiteAdapter(self.path,['customers','orders']))
        self.assertEqual(self.call(service=off)['error']['code'],'METHOD_UNSUPPORTED')
        cap=self.svc.adapter.capabilities()
        self.assertIn('relational-read/0.1-draft',cap['profiles'])

    def test_grouped_fk_sum_and_count(self):
        r=self.call();self.assertTrue(r['ok'],r)
        self.assertEqual(r['result']['rows'],[['Demo A',20000,2],['Demo B',15000,1]])
        self.assertEqual(r['result']['columns'],[{'name':'c1'},{'name':'a1'},{'name':'a2'}])
        import jsonschema
        jsonschema.validate(json.loads(EXAMPLE.read_text()),json.loads((EXAMPLE.parent/'request.schema.json').read_text()))

    def test_composite_fk_exact_pairs(self):
        with sqlite3.connect(self.path) as c:
            c.executescript('CREATE TABLE parent(a INTEGER,b INTEGER,PRIMARY KEY(b,a)); CREATE TABLE child(x INTEGER,y INTEGER,FOREIGN KEY(x,y) REFERENCES parent(b,a)); INSERT INTO parent VALUES(7,3); INSERT INTO child VALUES(3,7);')
        svc=Service(SQLiteAdapter(self.path,['parent','child'],relational_read=True))
        p={**self.plan,'table':'child','join':{'table':'parent','constraint_id':0,'pairs':[{'from_column':'x','to_column':'b'},{'from_column':'y','to_column':'a'}]},'columns':[{'table':'parent','column':'a'}],'aggregates':[{'function':'count','column':None}]}
        r=self.call(p,svc);self.assertTrue(r['ok'],r);self.assertEqual(r['result']['rows'],[[7,1]])
        p['join']['pairs'].reverse();self.assertEqual(self.call(p,svc)['error']['code'],'SQL_DENIED')
        p['join']['pairs'].pop();self.assertEqual(self.call(p,svc)['error']['code'],'SQL_DENIED')

    def test_unauthorized_target_and_tampering(self):
        hidden=Service(SQLiteAdapter(self.path,['orders'],relational_read=True))
        self.assertEqual(self.call(service=hidden)['error']['code'],'OBJECT_NOT_FOUND')
        for update in ({'constraint_id':999},{'pairs':[{'from_column':'id','to_column':'id'}]}):
            p=copy.deepcopy(self.plan);p['join'].update(update)
            self.assertEqual(self.call(p)['error']['code'],'SQL_DENIED')
        p=copy.deepcopy(self.plan);p['join']['table']='private_notes'
        self.assertFalse(self.call(p)['ok'])

    def test_aggregates_and_row_limit(self):
        p={**self.plan,'join':None,'columns':[],'aggregates':[{'function':fn,'column':{'table':'orders','column':'amount'}} for fn in ['sum','avg','min','max']]}
        r=self.call(p);self.assertTrue(r['ok'],r)
        self.assertEqual(r['result']['rows'][0][0],35000)
        self.assertAlmostEqual(r['result']['rows'][0][1],35000/3)
        self.assertEqual(r['result']['rows'][0][2:],[8000,15000])
        r=self.call({**self.plan,'max_rows':1})
        self.assertEqual(r['result']['row_count'],1);self.assertTrue(r['result']['truncated'])

    def test_dynamic_integer_storage_guard(self):
        with sqlite3.connect(self.path) as c:
            c.execute("UPDATE orders SET amount='not numeric' WHERE id=1")
        r=self.call();self.assertEqual(r['error']['code'],'QUERY_FAILED')

    def test_invalid_plan_and_binding(self):
        for p in [{**self.plan,'sql':'DELETE FROM orders'},{**self.plan,'max_rows':True},{**self.plan,'columns':[{'table':'customers','column':'name;DROP'}]},{**self.plan,'aggregates':[{'function':'sum','column':{'table':'customers','column':'name'}}]}]:
            self.assertFalse(self.call(p)['ok'])
        p={**self.plan,'filters':[{'column':{'table':'customers','column':'name'},'op':'=','value':"x' OR 1=1 --"}]}
        r=self.call(p);self.assertTrue(r['ok'],r);self.assertEqual(r['result']['rows'],[])

    def test_fake_ai_reviewed_execution(self):
        m=Mock();m.complete.return_value={'kind':'relational','plan':{k:v for k,v in self.plan.items() if k not in ('max_rows','timeout_ms')},'reason':'synthetic'}
        agent=QueryAgent(self.svc,m)
        with patch.object(self.svc.adapter,'query',side_effect=AssertionError('no rows during planning')):
            proposal=agent.plan('고객별 주문 금액',['orders','customers'],allow_metadata_to_model=True)
        self.assertEqual(proposal['request']['method'],'query.relational')
        self.assertIn('constraint_id',str(m.complete.call_args.args[1]))
        r=review_execute(self.svc,proposal,Terminal('EXECUTE\n'),io.StringIO())
        self.assertEqual(r['response']['result']['rows'],[['Demo A',20000,2],['Demo B',15000,1]])
        off=QueryAgent(Service(SQLiteAdapter(self.path,['customers','orders'])),m)
        with self.assertRaises(NaviError):off.plan('고객별 주문 금액',allow_metadata_to_model=True)
