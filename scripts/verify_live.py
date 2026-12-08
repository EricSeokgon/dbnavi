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
    rows=call('query.read',{'sql':'SELECT id, name FROM customers WHERE id >= ? ORDER BY id','parameters':[1],'max_rows':1})
    assert rows['rows']==[[1,'Demo A']] and rows['truncated']
    assert call('query.read',{'sql':'SELECT amount FROM orders WHERE id = ?','parameters':[3]})['rows']==[[{'type':'int64','value':'9007199254740993'}]]
    r=svc.call({'version':VERSION,'request_id':'deny','method':'query.read','params':{'sql':'DELETE FROM customers'}})
    assert not r['ok'] and r['error']['code']=='SQL_DENIED'
    print('PASS live JDBC JSON metadata, query, int64, policy')

async def verify_mcp(driver=None):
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
        server=StdioServerParameters(command=sys.executable,args=['-m','dbnavi','mcp-serve',*args],env=env)
        async with Client(server) as client:
            tools=await client.list_tools()
            assert {t.name for t in tools.tools}=={'db_capabilities','db_list_objects','db_describe_object','db_read_query'}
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
            print('PASS MCP stdio discovery, metadata, read, policy ('+('jdbc' if driver else 'sqlite')+')')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--postgres',action='store_true');a=p.parse_args()
    asyncio.run(verify_mcp())
    if a.postgres:
        driver=Path(os.environ['PGJDBC_JAR']).resolve(strict=True)
        verify_jdbc(driver)
        asyncio.run(verify_mcp(driver))
