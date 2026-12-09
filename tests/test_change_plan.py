import copy
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dbnavi.change_plan import ChangePolicy, ChangePlanService, digest_matches, fingerprint
from dbnavi.cli import init_demo
from dbnavi.core import NaviError, Service, SQLiteAdapter
from dbnavi.metadata import ContextService

ROOT=Path(__file__).resolve().parents[1]
EXT=ROOT/'spec/extensions/governed-write-plan'
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'

class ChangePlanTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.db=self.root/'demo.sqlite'
        init_demo(self.db)
        self.policy_doc=json.loads((ROOT/'examples/change-policy.sqlite.example.json').read_text())
        self.request=json.loads((EXT/'sqlite.example.json').read_text())
        self.core=Service(SQLiteAdapter(self.db,['customers','orders']))
        self.context=ContextService(self.core,KEY)
        self.service=self.make()

    def make(self,doc=None,context=None):
        return ChangePlanService(context or self.context,ChangePolicy(json.dumps(doc or self.policy_doc).encode(),KEY))

    def call(self,params=None,service=None):
        req={**self.request,'params':params if params is not None else self.request['params']}
        return (service or self.service).call(req)

    def success(self,params=None,service=None):
        r=self.call(params,service)
        self.assertTrue(r['ok'],r)
        return r['result']

    def test_draft_no_query_or_mutation_and_schemas(self):
        import jsonschema
        before=self.db.read_bytes()
        with patch.object(self.core.adapter,'query',side_effect=AssertionError('no row query allowed')):
            r=self.success()
        self.assertEqual(before,self.db.read_bytes())
        self.assertEqual(r['plan']['state'],'DRAFT')
        self.assertFalse(r['plan']['row_state_verified'])
        self.assertTrue(r['plan']['approval_required'])
        self.assertFalse(r['plan']['execution_performed'])
        self.assertFalse(r['persisted'])
        self.assertFalse(r['write_supported'])
        self.assertTrue(digest_matches(r))
        for data,schema in [(self.policy_doc,'policy'),(self.request,'request'),(r,'result')]:
            jsonschema.validate(data,json.loads((EXT/(schema+'.schema.json')).read_text()))

    def test_capability_and_default_disabled(self):
        cap=self.service.call({**self.request,'method':'capabilities.get','params':{}})['result']
        self.assertIn('change.plan',cap['operations'])
        self.assertFalse(cap['write_supported'])
        self.assertTrue(cap['read_only'])
        self.assertEqual(self.call(service=self.context)['error']['code'],'METHOD_UNSUPPORTED')
        for method in ('change.preview','change.apply','change.request_approval','change.status'):
            self.assertEqual(self.service.call({**self.request,'method':method})['error']['code'],'METHOD_UNSUPPORTED')

    def test_policy_deny_before_metadata(self):
        p=copy.deepcopy(self.request['params'])
        p['target_id'][-1]='orders'
        with patch.object(self.context,'call') as call:
            self.assertEqual(self.call(p)['error']['code'],'SQL_DENIED')
            call.assert_not_called()

    def test_existing_read_allowlist_still_applies(self):
        self.core.adapter.allowed=frozenset(['orders'])
        self.assertEqual(self.call()['error']['code'],'OBJECT_NOT_FOUND')

    def test_exact_keys_and_changes(self):
        p=self.request['params']
        cases=[{**p,'keys':{'missing':{'type':'int64','value':'1'}}},
               {**p,'new_values':{'id':{'type':'int64','value':'2'}},'expected_old':{'id':{'type':'int64','value':'1'}}},
               {**p,'new_values':{'status':{'type':'text','value':'DORMANT'}}},
               {**p,'operation':'delete'},{**p,'max_rows':2},{**p,'max_rows':True},
               {**p,'sql':'UPDATE customers SET name = ?'},{**p,'new_values':p['expected_old']}]
        for case in cases:
            with self.subTest(case=case):
                self.assertFalse(self.call(case)['ok'])

    def test_typed_int64_and_text_limits(self):
        p=self.request['params']
        for value in ('01','-0','+1','9223372036854775808','-9223372036854775809',1,True):
            self.assertFalse(self.call({**p,'keys':{'id':{'type':'int64','value':value}}})['ok'])
        r=self.success({**p,'keys':{'id':{'type':'int64','value':'9007199254740993'}}})
        self.assertEqual(r['plan']['keys'][0]['value']['value'],'9007199254740993')
        for bad in ({'type':'null','value':None},{'type':'text','value':'x'*1025},
                    {'type':'text','value':'한'*400},{'type':'text','value':'x\x00y'},
                    {'type':'int64','value':'1'}):
            self.assertFalse(self.call({**p,'new_values':{'name':bad}})['ok'])

    def test_policy_validation_and_scope(self):
        for field,value in [('ttl_seconds',0),('ttl_seconds',True),('source_key','wrong'),('rules',[])]:
            with self.assertRaises((NaviError,ValueError)):
                self.make({**self.policy_doc,field:value})
        d=copy.deepcopy(self.policy_doc);d['rules']*=2
        with self.assertRaises(NaviError):self.make(d)
        with self.assertRaises(ValueError):ChangePolicy(b'{"profile":"a","profile":"b"}',KEY)

    def test_digest_and_expiration(self):
        r=self.success()
        p=r['plan']
        delta=datetime.fromisoformat(p['expires_at'])-datetime.fromisoformat(p['created_at'])
        self.assertEqual(delta.total_seconds(),300)
        self.assertEqual(fingerprint({'a':1,'b':2}),fingerprint({'b':2,'a':1}))
        self.assertTrue(digest_matches(r))
        r['plan']['changes'][0]['new_value']['value']='changed'
        self.assertFalse(digest_matches(r))
        self.assertNotEqual(self.success()['plan']['plan_id'],p['plan_id'])

    def test_fingerprint_changes_with_metadata_and_policy(self):
        first=self.success()['plan']
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('ALTER TABLE customers ADD COLUMN extra TEXT')
        next_plan=self.success()['plan']
        self.assertNotEqual(first['metadata_fingerprint'],next_plan['metadata_fingerprint'])
        self.assertEqual(first['policy_fingerprint'],next_plan['policy_fingerprint'])
        d={**self.policy_doc,'revision':'synthetic-v2'}
        self.assertNotEqual(first['policy_fingerprint'],self.success(service=self.make(d))['plan']['policy_fingerprint'])

    def test_composite_key_order_and_nullable_text(self):
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('CREATE TABLE composite (a INTEGER,b INTEGER,n TEXT,PRIMARY KEY(b,a))')
        ctx=ContextService(Service(SQLiteAdapter(self.db,['composite'])),KEY)
        target=[KEY,None,'main','table','composite']
        d={**self.policy_doc,'rules':[{'target_id':target,'update_columns':['n']}]}
        svc=self.make(d,ctx)
        p={'operation':'update','target_id':target,'keys':{'a':{'type':'int64','value':'1'},'b':{'type':'int64','value':'2'}},
           'expected_old':{'n':{'type':'null','value':None}},'new_values':{'n':{'type':'text','value':'updated'}},'max_rows':1}
        r=self.success(p,svc)
        self.assertEqual([k['column'] for k in r['plan']['keys']],['b','a'])
        del p['keys']['b']
        self.assertEqual(self.call(p,svc)['error']['code'],'SQL_DENIED')

    def test_no_primary_key_and_unsupported_native_type(self):
        with closing(sqlite3.connect(self.db)) as c,c:
            c.executescript('CREATE TABLE no_pk(id INTEGER,n TEXT); CREATE TABLE unsupported(id INTEGER PRIMARY KEY,n REAL);')
        for table in ('no_pk','unsupported'):
            target=[KEY,None,'main','table',table]
            ctx=ContextService(Service(SQLiteAdapter(self.db,[table])),KEY)
            svc=self.make({**self.policy_doc,'rules':[{'target_id':target,'update_columns':['n']}]},ctx)
            p={**self.request['params'],'target_id':target,'expected_old':{'n':{'type':'text','value':'old'}},'new_values':{'n':{'type':'text','value':'new'}}}
            self.assertEqual(self.call(p,svc)['error']['code'],'SQL_DENIED')

    def test_cli_and_read_policy(self):
        def run(*args):
            return subprocess.run([sys.executable,'-m','dbnavi',*map(str,args)],cwd=ROOT,capture_output=True,text=True,timeout=15)
        args=['call','--db',self.db,'--allow-table','customers','--source-key',KEY,'--change-policy',ROOT/'examples/change-policy.sqlite.example.json']
        r=run(*args,'--request',EXT/'sqlite.example.json')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue(json.loads(r.stdout)['ok'])
        request=self.root/'denied.json'
        request.write_text(json.dumps({**self.request,'method':'query.read','params':{'sql':'UPDATE customers SET name = ?','parameters':['new']}}))
        r=run(*args,'--request',request)
        self.assertEqual(json.loads(r.stdout)['error']['code'],'SQL_DENIED')
