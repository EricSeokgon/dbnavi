"""PostgreSQL JSON subprocess and official MCP stdio integration (disposable DB only)."""
import argparse
import asyncio
import os
from pathlib import Path
import sys
from unittest.mock import patch
import tempfile
from dbnavi.cli import init_demo
from dbnavi.core import VERSION
from dbnavi.wire import JdbcService

ROOT=Path(__file__).resolve().parents[1]
JAR=ROOT/'java-core/build/dbnavi-wire.jar'

def verify_jdbc(driver):
    svc=JdbcService(JAR,driver)
    def call(method,params):
        r=svc.call({'version':VERSION,'request_id':'integration-한글','method':method,'params':params})
        assert r['ok'],r
        return r['result']
    assert call('capabilities.get',{})['dialect']=='postgresql'
    assert {x['name'] for x in call('schema.list',{})['objects']}=={'customers','orders'}
    assert call('schema.describe',{'name':'customers'})['columns'][0]['primary_key_position']==1
    fk=call('schema.describe',{'name':'orders'})['foreign_keys']
    assert len(fk)==1 and fk[0]['from_column']=='customer_id' and fk[0]['to_table']=='customers' and fk[0]['to_column']=='id' and fk[0]['position']==0
    print('PASS PostgreSQL declared FK through Java JSON wire')
    rows=call('query.read',{'sql':'SELECT id, name FROM customers WHERE id >= ? ORDER BY id','parameters':[1],'max_rows':1})
    assert rows['rows']==[[1,'Demo A']] and rows['truncated']
    assert call('query.read',{'sql':'SELECT amount FROM orders WHERE id = ?','parameters':[3]})['rows']==[[{'type':'int64','value':'9007199254740993'}]]
    r=svc.call({'version':VERSION,'request_id':'deny','method':'query.read','params':{'sql':'DELETE FROM customers'}})
    assert not r['ok'] and r['error']['code']=='SQL_DENIED'
    print('PASS live JDBC JSON metadata, query, int64, policy')

def verify_values(driver):
    import json
    import jsonschema
    value_schema=json.loads((ROOT/'spec/extensions/canonical-values/value.schema.json').read_text())
    def call(svc,method,params):
        return svc.call({'version':VERSION,'request_id':'canonical-value','method':method,'params':params})
    env={'DBNAVI_CANONICAL_VALUES':'1','DBNAVI_ALLOWED_TABLES':'customers,orders,canonical_demo'}
    with patch.dict(os.environ,env):
        svc=JdbcService(JAR,driver)
        cap=call(svc,'capabilities.get',{})
        assert cap['ok'] and 'canonical-values/0.1-draft' in cap['result']['profiles']
        sql='SELECT amount, day, clock, local_ts, instant, raw_json, normalized_json FROM canonical_demo WHERE id = ?'
        r=call(svc,'query.read',{'sql':sql,'parameters':[1]})
        assert r['ok'],r
        cells=r['result']['rows'][0]
        for cell in cells:
            jsonschema.validate(cell,value_schema)
        assert cells[0]=={'type':'decimal','value':'12345678901234567890.1234567890','scale':10}
        assert cells[4]=={'type':'timestamp_with_timezone','value':'2026-12-08T03:34:56.123456Z'}
        assert cells[6]=={'type':'json','format':'jsonb','value':'null'}
        nulls=call(svc,'query.read',{'sql':sql,'parameters':[2]})
        assert nulls['ok'] and nulls['result']['rows']==[[None]*7]
    print('PASS canonical values through Java JSON wire')


def verify_agent(driver):
    # No external or real model is called in CI. Test the complete metadata ->
    # structured-plan -> approved query path with a deterministic fake model.
    from dbnavi.agent import QueryAgent, review_execute
    from dbnavi.metadata import ContextService
    from dbnavi.glossary import Glossary, GlossaryService
    from io import StringIO
    class FakeModel:
        def complete(self,system,payload):
            assert payload['context']['dialect']=='postgresql'
            assert [t['table'] for t in payload['context']['tables']]==['orders']
            assert '주문금액' in str(payload)
            return {'kind':'select','table':'orders','columns':['id','amount'],
                    'filters':[{'column':'customer_id','op':'=','value':1}],
                    'order_by':{'column':'id','direction':'asc'},'reason':'synthetic fixture'}
    class Terminal(StringIO):
        def isatty(self): return True
    key='47a0a450-5e83-4f93-961d-0754f72b7bad'
    service=GlossaryService(ContextService(JdbcService(JAR,driver),key),
                            Glossary.load(ROOT/'examples/glossary.postgres.example.json',key))
    p=QueryAgent(service,FakeModel()).plan('고객 1의 주문금액',['orders'],allow_metadata_to_model=True)
    assert p['status']=='proposed' and not p['executed']
    r=review_execute(service,p,Terminal('EXECUTE\n'),StringIO())
    assert r['status']=='executed',r
    assert r['response']['result']['rows']==[[1,20000],[3,{'type':'int64','value':'9007199254740993'}]]
    print('PASS AI agent planning and approved PostgreSQL execution (fake model)')


def verify_relational(driver):
    import copy
    import json
    from dbnavi.agent import QueryAgent,review_execute
    from io import StringIO
    def call(svc,method,params):
        return svc.call({'version':VERSION,'request_id':'relational-live','method':method,'params':params})
    with patch.dict(os.environ,{'DBNAVI_RELATIONAL_READ':'1'}):
        svc=JdbcService(JAR,driver)
        p=json.loads((ROOT/'spec/extensions/relational-read/sqlite.example.json').read_text())['params']
        fk=call(svc,'schema.describe',{'name':'orders'})['result']['foreign_keys'][0]
        p['join']['constraint_id']=fk['constraint_id']
        r=call(svc,'query.relational',p)
        assert r['ok'],r
        assert r['result']['rows']==[['Demo A',{'type':'decimal','value':'9007199254760993','scale':0},2],['Demo B',{'type':'decimal','value':'15000','scale':0},1]],r
        assert call(svc,'query.relational',{**p,'max_rows':1})['result']['truncated']
        import jsonschema
        cap=call(svc,'capabilities.get',{})['result']
        assert 'query.explain' in cap['operations'] and 'query-explain/0.1-draft' in cap['profiles']
        explanation=call(svc,'query.explain',{**p,'max_rows':1})
        assert explanation['ok'],explanation
        plan=explanation['result']
        jsonschema.validate(plan,json.loads((ROOT/'spec/extensions/query-explain/result.schema.json').read_text()))
        assert not plan['execution_performed'] and not plan['analyze']
        assert plan['row_count']>1 and plan['row_count']==len(plan['rows'])
        lines='\n'.join(row[0] for row in plan['rows'])
        assert 'cost=' in lines and 'actual time=' not in lines and 'Demo A' not in lines,lines
        from dbnavi.diagnostics import analyze_explain
        diagnostic=analyze_explain(plan)
        assert diagnostic['plan_lines']==len(plan['rows'])
        assert not diagnostic['actual_runtime_measured'] and not diagnostic['index_creation_performed']
        assert sum(diagnostic['node_counts'].values())==len(plan['rows'])
        print('PASS PostgreSQL native explain diagnostics')
        assert call(svc,'query.explain',{**p,'analyze':True})['error']['code']=='INVALID_ARGUMENT'
        bad=copy.deepcopy(p);bad['join']['pairs'][0]['from_column']='id'
        assert call(svc,'query.relational',bad)['error']['code']=='SQL_DENIED'
        assert call(svc,'query.explain',bad)['error']['code']=='SQL_DENIED'
        class FakeModel:
            def complete(self,system,payload):
                assert payload['context']['relational_read']
                return {'kind':'relational','plan':{k:v for k,v in p.items() if k not in ('max_rows','timeout_ms')},'reason':'synthetic'}
        class Terminal(StringIO):
            def isatty(self): return True
        proposed=QueryAgent(svc,FakeModel()).plan('고객별 주문 금액',['orders','customers'],timeout_ms=5000,allow_metadata_to_model=True)
        assert proposed['request']['method']=='query.relational'
        executed=review_execute(svc,proposed,Terminal('EXECUTE\n'),StringIO())
        assert executed['response']['result']['rows']==r['result']['rows']
        with patch.dict(os.environ,{'DBNAVI_ALLOWED_TABLES':'orders'}):
            denied=call(svc,'query.relational',p)
            assert not denied['ok'] and denied['error']['code']=='OBJECT_NOT_FOUND'
            assert call(svc,'query.explain',p)['error']['code']=='OBJECT_NOT_FOUND'
        with patch.dict(os.environ,{'DBNAVI_ALLOWED_TABLES':'fk_parent,fk_child'}):
            edges=[e for e in call(svc,'schema.describe',{'name':'fk_child'})['result']['foreign_keys'] if e['to_table']=='fk_parent']
            assert len(edges)==2
            composite={**p,'table':'fk_child','join':{'table':'fk_parent','constraint_id':edges[0]['constraint_id'],'pairs':[{'from_column':e['from_column'],'to_column':e['to_column']} for e in edges]},'columns':[],'aggregates':[{'function':'count','column':None}]}
            result=call(svc,'query.relational',composite)
            assert result['ok'] and result['result']['rows']==[[0]],result
            composite['join']['pairs'].reverse()
            assert call(svc,'query.relational',composite)['error']['code']=='SQL_DENIED'
    print('PASS relational FK/grouped aggregate and reviewed AI execution (fake model)')
    print('PASS non-executing PostgreSQL explain, schema, plan bounds and policy')


def verify_audit(driver):
    import json
    from dbnavi.audit import AuditStore, AuditedService, init_audit
    with tempfile.TemporaryDirectory() as td, patch.dict(os.environ,{'DBNAVI_RELATIONAL_READ':'1'}):
        path=Path(td)/'audit.sqlite'
        init_audit(path)
        store=AuditStore(path)
        svc=AuditedService(JdbcService(JAR,driver),store,'sdk')
        def call(method,params):
            return svc.call({'version':VERSION,'request_id':'private-request-id','method':method,'params':params})
        p={'table':'orders','join':None,'columns':[{'table':'orders','column':'id'}],
           'aggregates':[],'filters':[],'max_rows':1,'timeout_ms':5000}
        assert call('query.explain',p)['ok']
        assert call('query.relational',p)['ok']
        assert call('query.read',{'sql':'DELETE FROM orders'})['error']['code']=='SQL_DENIED'
        events=store.history()['events']
        assert [e['status'] for e in events]==['denied','succeeded','succeeded']
        assert events[1]['output_count']==1 and events[1]['truncated']
        assert 'private-request-id' not in json.dumps(events)
        assert 'DELETE' not in json.dumps(events)
        from dbnavi.diagnostics import history_stats
        stats=history_stats(store.history())
        assert stats['completed_classified_attempts']==3
        assert stats['success_rate_percent']==66.67
        print('PASS live PostgreSQL audit window statistics')
    print('PASS audited live PostgreSQL read/explain and denial')


def verify_change_planning(driver):
    import json
    import jsonschema
    from dbnavi.change_plan import ChangePlanService,ChangePolicy,digest_matches
    from dbnavi.metadata import ContextService
    key='47a0a450-5e83-4f93-961d-0754f72b7bad'
    ctx=ContextService(JdbcService(JAR,driver),key)
    policy=ChangePolicy.load(ROOT/'examples/change-policy.postgres.example.json',key)
    svc=ChangePlanService(ctx,policy)
    req=json.loads((ROOT/'spec/extensions/governed-write-plan/sqlite.example.json').read_text())
    req['params']['target_id']=[key,'dbnavi_test','dbnavi_demo','table','customers']
    def read_name():
        r=svc.call({'version':VERSION,'request_id':'check-read','method':'query.read','params':{'sql':'SELECT name FROM customers WHERE id = ?','parameters':[1]}})
        assert r['ok'],r
        return r['result']['rows']
    before=read_name()
    r=svc.call(req)
    assert r['ok'],r
    result=r['result']
    jsonschema.validate(result,json.loads((ROOT/'spec/extensions/governed-write-plan/result.schema.json').read_text()))
    assert digest_matches(result) and not result['plan']['row_state_verified'] and not result['write_supported']
    assert read_name()==before
    assert svc.call({**req,'method':'change.apply'})['error']['code']=='METHOD_UNSUPPORTED'
    with patch.dict(os.environ,{'DBNAVI_ALLOWED_TABLES':'orders'}):
        assert svc.call(req)['error']['code']=='OBJECT_NOT_FOUND'
    print('PASS PostgreSQL metadata-only governed change planning and no mutation')
    from dbnavi.change_review import ChangeReviewService,ChangeReviewStore,init_change_store,reference
    from io import StringIO
    class Terminal(StringIO):
        def isatty(self): return True
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'review.sqlite';init_change_store(path)
        review=ChangeReviewService(svc,ChangeReviewStore(path))
        def call(method,params):
            r=review.call({'version':VERSION,'request_id':'review-live','method':method,'params':params})
            assert r['ok'],r
            return r['result']
        d=call('change.plan',req['params'])
        p=call('change.preview',{'draft':d})
        assert p['row_state_verified'] and p['state']=='PREVIEWED'
        assert p['preview']['changes'][0]['before']=={'type':'text','value':'Demo A'}
        jsonschema.validate(p,json.loads((ROOT/'spec/extensions/governed-change-review/result.schema.json').read_text()))
        assert call('change.request_approval',reference(d))['state']=='APPROVAL_PENDING'
        approved=review.review(d,Terminal('APPROVE\n'),StringIO())
        assert approved['state']=='APPROVED' and not approved['execution_performed'] and not approved['write_supported']
        assert call('change.status',reference(d))['approval_status']=='APPROVED'
        wrong={**req['params'],'expected_old':{'name':{'type':'text','value':'wrong'}}}
        stale=call('change.preview',{'draft':call('change.plan',wrong)})
        assert stale['state']=='STALE' and stale['stale_reason']=='OLD_VALUE_MISMATCH' and stale['preview'] is None
        assert read_name()==before
        assert review.call({**req,'method':'change.apply'})['error']['code']=='METHOD_UNSUPPORTED'
    print('PASS PostgreSQL verified before-values and persisted local approval without mutation')


async def verify_mcp(driver=None, context=False, values=False, glossary=False, audit=False):
    from mcp import Client, StdioServerParameters
    import jsonschema
    import json
    schema=json.loads((ROOT/'spec/response.schema.json').read_text())
    with tempfile.TemporaryDirectory() as td:
        demo=Path(td)/'demo.sqlite';init_demo(demo)
        env={'PYTHONPATH':str(ROOT)}
        if driver:
            env.update({k:v for k,v in os.environ.items() if k.startswith('DBNAVI_')})
            if values:
                env.update({'DBNAVI_CANONICAL_VALUES':'1','DBNAVI_ALLOWED_TABLES':'customers,orders,canonical_demo'})
            args=['--engine','jdbc','--jdbc-jar',str(JAR),'--pgjdbc-jar',str(driver)]
        else:
            args=['--db',str(demo),'--allow-table','customers','--allow-table','orders']
        if context:
            args += ['--source-key','47a0a450-5e83-4f93-961d-0754f72b7bad']
        if glossary:
            assert context
            args += ['--glossary',str(ROOT/('examples/glossary.postgres.example.json' if driver else 'examples/glossary.sqlite.example.json'))]
        if audit:
            from dbnavi.audit import AuditStore, init_audit
            audit_path=Path(td)/'mcp-audit.sqlite'
            init_audit(audit_path)
            args += ['--audit-db',str(audit_path)]
        server=StdioServerParameters(command=sys.executable,args=['-m','dbnavi','mcp-serve',*args],env=env)
        async with Client(server) as client:
            tools=await client.list_tools()
            expected={'db_capabilities','db_list_objects','db_describe_object','db_read_query'}
            if context: expected.add('db_metadata_context')
            if glossary: expected.update(('db_metadata_search','db_business_context'))
            assert {t.name for t in tools.tools}==expected
            assert all(isinstance(t.output_schema, dict) and t.output_schema.get('type') == 'object' for t in tools.tools), 'All DBNavi tools must advertise structured object output'
            async def call(name,params):
                r=await client.call_tool(name,params)
                assert not r.is_error, r
                obj=r.structured_content
                assert isinstance(obj, dict), f'{name}: structured object output is required'
                jsonschema.validate(obj,schema)
                return obj
            cap=await call('db_capabilities',{})
            assert cap['ok'] and cap['result']['dialect']==('postgresql' if driver else 'sqlite')
            assert (await call('db_list_objects',{}))['ok']
            assert (await call('db_describe_object',{'name':'customers'}))['ok']
            q=await call('db_read_query',{'sql':'SELECT id, name FROM customers WHERE id >= ? ORDER BY id','parameters':[1],'max_rows':1})
            assert q['ok'] and q['result']['rows']==[[1,'Demo A']] and q['result']['truncated']
            bad=await call('db_read_query',{'sql':'DELETE FROM customers'})
            assert not bad['ok'] and bad['error']['code']=='SQL_DENIED'
            if context:
                assert 'metadata.context' in cap['result']['operations']
                ctx=await call('db_metadata_context',{'name':'orders'})
                assert ctx['ok'] and ctx['result']['object_id'][-1]=='orders'
                ctx_schema=json.loads((ROOT/'spec/extensions/metadata-context/result.schema.json').read_text())
                jsonschema.validate(ctx['result'],ctx_schema)
                assert ctx['result']['relationship_coverage']=='visible_declared_only'
                edges=ctx['result']['relationships']
                assert len(edges)==1 and edges[0]['from_column_id'][-1]=='customer_id'
                assert edges[0]['to_object_id'][-1]=='customers' and edges[0]['to_column']=='id'
                assert edges[0]['position']==0 and edges[0]['provenance']=='declared_foreign_key'
                denied=await call('db_metadata_context',{'name':'private_notes'})
                assert not denied['ok'] and denied['error']['code']=='OBJECT_NOT_FOUND'
                print('PASS optional MCP metadata context ('+('jdbc' if driver else 'sqlite')+')')
            if glossary:
                assert 'business-glossary/0.1-draft' in cap['result']['profiles']
                assert 'metadata-context/0.1-draft' in cap['result']['profiles']
                schema_business=json.loads((ROOT/'spec/extensions/business-glossary/result.schema.json').read_text())
                found=await call('db_metadata_search',{'query':'매출액'})
                assert found['ok'],found
                jsonschema.validate(found['result'],schema_business)
                assert [x['term_id'] for x in found['result']['matches']]==['order.amount']
                ctx=await call('db_business_context',{'name':'orders'})
                assert ctx['ok'],ctx
                jsonschema.validate(ctx['result'],schema_business)
                assert [x['term_id'] for x in ctx['result']['terms']]==['order.amount','order.customer']
                hidden=await call('db_metadata_search',{'query':'숨김용어'})
                assert hidden['ok'] and hidden['result']['matches']==[]
                draft=await call('db_metadata_search',{'query':'미승인용어'})
                assert draft['ok'] and draft['result']['matches']==[]
                print('PASS business glossary search and context ('+('jdbc' if driver else 'sqlite')+')')
            if values:
                assert 'canonical-values/0.1-draft' in cap['result']['profiles']
                assert 'metadata-context/0.1-draft' in cap['result']['profiles']
                q=await call('db_read_query',{'sql':'SELECT amount, instant, normalized_json FROM canonical_demo WHERE id = ?','parameters':[1]})
                assert q['ok'] and q['result']['rows']==[[{'type':'decimal','value':'12345678901234567890.1234567890','scale':10},{'type':'timestamp_with_timezone','value':'2026-12-08T03:34:56.123456Z'},{'type':'json','format':'jsonb','value':'null'}]]
                print('PASS canonical values through official MCP stdio')
            print('PASS MCP stdio discovery, metadata, read, policy ('+('jdbc' if driver else 'sqlite')+')')
        if audit:
            events=AuditStore(audit_path).history()['events']
            assert any(e['status']=='succeeded' and e['operation']=='query.read' for e in events)
            assert any(e['status']=='denied' and e['error_code']=='SQL_DENIED' for e in events)
            assert all(e['transport']=='mcp' and e['review']=='not_recorded' for e in events)
            assert 'Demo A' not in json.dumps(events)
            print('PASS privacy-minimized audit through official MCP ('+('jdbc' if driver else 'sqlite')+')')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--postgres',action='store_true');a=p.parse_args()
    asyncio.run(verify_mcp())
    asyncio.run(verify_mcp(context=True))
    asyncio.run(verify_mcp(context=True,glossary=True,audit=True))
    if a.postgres:
        driver=Path(os.environ['PGJDBC_JAR']).resolve(strict=True)
        verify_jdbc(driver)
        asyncio.run(verify_mcp(driver))
        asyncio.run(verify_mcp(driver,context=True))
        verify_values(driver)
        verify_agent(driver)
        verify_relational(driver)
        verify_audit(driver)
        verify_change_planning(driver)
        asyncio.run(verify_mcp(driver,context=True,values=True))
        asyncio.run(verify_mcp(driver,context=True,values=True,glossary=True,audit=True))
