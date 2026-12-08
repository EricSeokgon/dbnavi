"""PostgreSQL JSON subprocess and official MCP stdio integration (disposable DB only)."""
import argparse
import asyncio
import os
from pathlib import Path
import sys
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

async def verify_mcp(driver=None, context=False):
    from mcp import Client, StdioServerParameters
    import jsonschema
    import json
    schema=json.loads((ROOT/'spec/response.schema.json').read_text())
    with tempfile.TemporaryDirectory() as td:
        demo=Path(td)/'demo.sqlite';init_demo(demo)
        env={'PYTHONPATH':str(ROOT)}
        if driver:
            env.update({k:v for k,v in os.environ.items() if k.startswith('DBNAVI_')})
            args=['--engine','jdbc','--jdbc-jar',str(JAR),'--pgjdbc-jar',str(driver)]
        else:
            args=['--db',str(demo),'--allow-table','customers','--allow-table','orders']
        if context:
            args += ['--source-key','47a0a450-5e83-4f93-961d-0754f72b7bad']
        server=StdioServerParameters(command=sys.executable,args=['-m','dbnavi','mcp-serve',*args],env=env)
        async with Client(server) as client:
            tools=await client.list_tools()
            expected={'db_capabilities','db_list_objects','db_describe_object','db_read_query'}
            if context: expected.add('db_metadata_context')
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
            print('PASS MCP stdio discovery, metadata, read, policy ('+('jdbc' if driver else 'sqlite')+')')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--postgres',action='store_true');a=p.parse_args()
    asyncio.run(verify_mcp())
    asyncio.run(verify_mcp(context=True))
    if a.postgres:
        driver=Path(os.environ['PGJDBC_JAR']).resolve(strict=True)
        verify_jdbc(driver)
        asyncio.run(verify_mcp(driver))
        asyncio.run(verify_mcp(driver,context=True))
