import copy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from dbnavi.cli import init_demo
from dbnavi.core import Service, SQLiteAdapter, VERSION
from dbnavi.glossary import Glossary, GlossaryService
from dbnavi.metadata import ContextService

ROOT=Path(__file__).resolve().parents[1]
EXT=ROOT/'spec/extensions/business-glossary'
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'

def request(method='metadata.search',params=None):
    return {'version':VERSION,'request_id':'glossary-한글','method':method,
            'params':{'query':'매출액'} if params is None else params}

class GlossaryTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.path=Path(td.name)/'demo.sqlite';init_demo(self.path)
        self.config=json.loads((ROOT/'examples/glossary.sqlite.example.json').read_text(encoding='utf-8'))
        self.core=Service(SQLiteAdapter(self.path,['orders','customers']))
        self.context=ContextService(self.core,KEY)
        self.svc=self.make()

    def make(self,config=None,context=None):
        return GlossaryService(context or self.context,Glossary(json.dumps(config if config is not None else self.config).encode(),KEY))

    def success(self,req):
        r=self.svc.call(req)
        self.assertTrue(r['ok'],r)
        import jsonschema
        jsonschema.validate(req,json.loads((EXT/'request.schema.json').read_text()))
        jsonschema.validate(r,json.loads((ROOT/'spec/response.schema.json').read_text()))
        jsonschema.validate(r['result'],json.loads((EXT/'result.schema.json').read_text()))
        return r['result']

    def test_optional_and_capabilities(self):
        self.assertEqual(self.context.call(request())['error']['code'],'METHOD_UNSUPPORTED')
        cap=self.svc.call(request('capabilities.get',{}))['result']
        self.assertIn('business-glossary/0.1-draft',cap['profiles'])
        self.assertIn('metadata-context/0.1-draft',cap['profiles'])
        self.assertIn('metadata.search',cap['operations'])
        self.assertFalse(cap['write_supported'])

    def test_korean_alias_and_provenance(self):
        result=self.success(request())
        self.assertEqual(len(result['matches']),1)
        item=result['matches'][0]
        self.assertEqual(item['target_id'],[KEY,None,'main','table','orders','amount'])
        self.assertEqual(item['term'],'주문금액')
        self.assertEqual(item['matched_fields'],['alias'])
        self.assertEqual(item['score'],90)
        self.assertEqual(item['approval_status'],'operator_asserted_approved')
        self.assertEqual(item['provenance']['source'],'operator_glossary')
        self.assertEqual(item['trust'],'untrusted_data')

    def test_unicode_search(self):
        r=self.success(request(params={'query':'  ＳＡＬＥＳ  '}))
        self.assertEqual(r['matches'][0]['term_id'],'order.amount')
        r=self.success(request(params={'query':'주문금액'}))
        self.assertEqual(r['matches'][0]['score'],100)

    def test_business_context_and_technical_schema_unchanged(self):
        r=self.success(request('metadata.business_context',{'name':'orders'}))
        self.assertEqual([x['term_id'] for x in r['terms']],['order.amount','order.customer'])
        self.assertEqual(r['context'],self.context.call(request('metadata.context',{'name':'orders'}))['result'])
        import jsonschema
        jsonschema.validate(r['context'],json.loads((ROOT/'spec/extensions/metadata-context/result.schema.json').read_text()))

    def test_hidden_draft_and_retired(self):
        self.config['entries'].append({**self.config['entries'][0],'term_id':'retired','term':'폐기용어','status':'retired','aliases':[]})
        self.svc=self.make()
        for q in ['숨김용어','hidden mapping','미승인용어','폐기용어','private_notes']:
            self.assertEqual(self.success(request(params={'query':q}))['matches'],[])
        r=self.svc.call(request('metadata.business_context',{'name':'private_notes'}))
        self.assertEqual(r['error']['code'],'OBJECT_NOT_FOUND')
        self.assertNotIn('private_notes',json.dumps(r))

    def test_recheck_permissions_each_call(self):
        self.assertEqual(len(self.success(request())['matches']),1)
        self.core.adapter.allowed=frozenset({'customers'})
        self.assertEqual(self.success(request())['matches'],[])

    def test_stale_column_and_catalog(self):
        self.config['entries'][0]['target_id'][-1]='missing_column'
        self.assertEqual(self.make().call(request())['result']['matches'],[])
        self.config['entries'][0]['target_id']=[KEY,'wrong_catalog','main','table','orders','amount']
        self.assertEqual(self.make().call(request())['result']['matches'],[])

    def test_column_renamed_after_start(self):
        self.assertEqual(len(self.success(request())['matches']),1)
        with sqlite3.connect(self.path) as c:
            c.execute('ALTER TABLE orders RENAME COLUMN amount TO renamed_amount')
        self.assertEqual(self.success(request())['matches'],[])

    def test_invalid_requests_and_no_write(self):
        for p in [{},{'query':' '},{'query':'x','limit':True},{'query':'x','limit':21},{'query':'x','glossary':'other.json'},{'query':'\x00'}]:
            self.assertEqual(self.svc.call(request(params=p))['error']['code'],'INVALID_ARGUMENT')
        self.assertEqual(self.svc.call({**request(),'version':'other'})['error']['code'],'VERSION_UNSUPPORTED')
        self.assertEqual(self.svc.call(request('change.apply',{}))['error']['code'],'METHOD_UNSUPPORTED')

    def test_search_is_only_metadata_and_bounded(self):
        with patch.object(self.core.adapter,'query',side_effect=AssertionError('no row queries')):
            with patch.object(self.core.adapter,'describe',wraps=self.core.adapter.describe) as describe:
                r=self.success(request(params={'query':'orders','limit':1}))
                self.assertEqual(len(r['matches']),1)
                self.assertTrue(r['truncated'])
                self.assertEqual(describe.call_count,1)

    def test_backend_error_fails_closed(self):
        with patch.object(self.context,'call',return_value={'ok':False,'error':{'code':'SOURCE_UNAVAILABLE','message':'private detail'}}):
            r=self.svc.call(request())
            self.assertFalse(r['ok'])
            self.assertEqual(r['error']['code'],'SOURCE_UNAVAILABLE')
            self.assertNotIn('private detail',str(r))

    def test_time_budget(self):
        with patch('dbnavi.glossary.time.monotonic',side_effect=[0,16]):
            self.assertEqual(self.svc.call(request())['error']['code'],'QUERY_TIMEOUT')

    def test_config_schema_and_rejections(self):
        import jsonschema
        jsonschema.validate(self.config,json.loads((EXT/'glossary.schema.json').read_text()))
        cases=[]
        bad=copy.deepcopy(self.config);bad['source_key']='bd74d9c4-9ba1-4c31-94be-b3bf5f3f0d2c';cases.append(bad)
        bad=copy.deepcopy(self.config);bad['entries'].append(bad['entries'][0]);cases.append(bad)
        bad=copy.deepcopy(self.config);bad['entries'][0]['target_id'][0]='wrong';cases.append(bad)
        bad=copy.deepcopy(self.config);bad['entries'][0]['status']='inferred';cases.append(bad)
        bad=copy.deepcopy(self.config);bad['entries'][0]['aliases']=['sales','ＳＡＬＥＳ'];cases.append(bad)
        bad=copy.deepcopy(self.config);bad['entries'][0]['sql']='SELECT *';cases.append(bad)
        for c in cases:
            with self.assertRaises(ValueError):
                Glossary(json.dumps(c).encode(),KEY)
        for raw in (b'{"profile":"a","profile":"b"}',b' '*65537):
            with self.assertRaises(ValueError):
                Glossary(raw,KEY)

    def test_cli(self):
        r=subprocess.run([sys.executable,'-m','dbnavi','call','--db',str(self.path),
            '--allow-table','orders','--allow-table','customers','--source-key',KEY,
            '--glossary',str(ROOT/'examples/glossary.sqlite.example.json'),
            '--request',str(EXT/'search.example.json')],cwd=ROOT,capture_output=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout)['result']['matches'][0]['term_id'],'order.amount')
