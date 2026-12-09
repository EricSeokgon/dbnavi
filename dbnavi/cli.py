from __future__ import annotations
import argparse
import json
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from .core import SQLiteAdapter, Service, NaviError, VERSION
from . import display_version
from .metadata import ContextService
from .glossary import Glossary, GlossaryService
from .agent import QueryAgent, review_execute
from .llm import (LocalChatModel, DEFAULT_ENDPOINT, DEFAULT_TIMEOUT_SECONDS,
                  MAX_TIMEOUT_SECONDS, REASONING_EFFORTS, validate_model_controls)
from .audit import AuditStore, AuditedService, init_audit
from .change_plan import ChangePolicy, ChangePlanService
from .change_agent import ChangeAgent
from .change_review import ChangeReviewService, ChangeReviewStore, init_change_store
from .sqlite_apply import SandboxPolicy, init_write_demo, apply_change, apply_status, reconcile_change
from . import postgres_apply
from .diagnostics import classify_error, analyze_explain, history_stats, repair_once
from .wire import JdbcService, decode, encode, error, MAX_INPUT


def init_demo(path: Path):
    # Exclusive creation: never overwrite an existing database.
    with path.open('xb'):
        pass
    try:
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.executescript('''
            CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL);
            CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id), amount INTEGER NOT NULL);
            CREATE TABLE private_notes(id INTEGER PRIMARY KEY, note TEXT NOT NULL);
            INSERT INTO customers VALUES (1,'Demo A','ACTIVE'),(2,'Demo B','ACTIVE'),(3,'Demo C','DORMANT');
            INSERT INTO orders VALUES (1,1,12000),(2,1,8000),(3,2,15000);
            INSERT INTO private_notes VALUES (1,'synthetic restricted value');
            ''')
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def main(argv=None):
    parser=argparse.ArgumentParser(prog='dbnavi')
    parser.add_argument('--version', action='version', version=f'DBNavi v{display_version()} (spec {VERSION})')
    sub=parser.add_subparsers(dest='command',required=True)
    demo=sub.add_parser('init-demo',help='Create a new synthetic demo SQLite file')
    demo.add_argument('--db',required=True,type=Path)
    write_demo=sub.add_parser('init-write-demo',help='Create a new exclusive synthetic write sandbox')
    write_demo.add_argument('--db',required=True,type=Path)
    init_log=sub.add_parser('init-audit',help='Create a new separate local audit database')
    init_log.add_argument('--audit-db',required=True,type=Path)
    init_change=sub.add_parser('init-change-store',help='Create a new separate operator review database')
    init_change.add_argument('--change-state-db',required=True,type=Path)
    writes=sub.add_parser('write-history',help='Read local bound change history; no source connection')
    writes.add_argument('--change-state-db',required=True,type=Path)
    writes.add_argument('--limit',type=int,default=20)
    profile_init=sub.add_parser('init-studio-profiles',help='Create a separate private Studio profile store')
    profile_init.add_argument('--profile-db',required=True,type=Path)
    history=sub.add_parser('history',help='Read bounded local query history; no source/model connection')
    history.add_argument('--audit-db',required=True,type=Path)
    history.add_argument('--limit',type=int,default=20)
    stats=sub.add_parser('stats',help='Summarize bounded local query history')
    stats.add_argument('--audit-db',required=True,type=Path)
    stats.add_argument('--limit',type=int,default=100)
    diagnose=sub.add_parser('diagnose',help='Classify one standard error code locally')
    diagnose.add_argument('error_code')
    analyze=sub.add_parser('analyze-plan',help='Analyze a saved non-executing explain response locally')
    analyze.add_argument('--response',type=Path,required=True)
    for name in ('call','mcp-serve','ask','studio','studio-change','propose-change','review-change','apply-change','apply-status','reconcile-change'):
        p=sub.add_parser(name)
        p.add_argument('--audit-db',type=Path,help='Opt-in initialized separate local audit database')
        p.add_argument('--glossary',type=Path,help='Trusted local operator glossary JSON; requires --source-key')
        p.add_argument('--source-key',help='Enable experimental metadata context with an operator-owned stable UUID')
        p.add_argument('--engine', choices=('sqlite','jdbc'), default='sqlite')
        p.add_argument('--db',type=Path)
        p.add_argument('--allow-table',action='append')
        p.add_argument('--jdbc-jar',type=Path,help='Trusted local DBNavi wire JAR')
        p.add_argument('--pgjdbc-jar',type=Path,help='Trusted local PostgreSQL JDBC driver JAR')
        if name=='studio':
            p.add_argument('--profile-db',type=Path,help='Open the local connection manager instead of a direct source')
            p.add_argument('--enable-query-explain',action='store_true',help='Opt in to structured explain for managed-profile sessions only')
        if name=='call':
            p.add_argument('--request',default='-',help='UTF-8 JSON request path or - for stdin')
        if name in ('call','review-change','apply-change','apply-status','reconcile-change','studio-change'):
            p.add_argument('--change-policy',type=Path,required=name!='call',help='Trusted local planning policy; requires --source-key')
            p.add_argument('--change-state-db',type=Path,required=name!='call',help='Separate initialized local review database')
            p.add_argument('--write-policy',type=Path,required=name in ('apply-change','apply-status','reconcile-change','studio-change'),help='Separate synthetic SQLite or PostgreSQL write policy')
        if name in ('review-change','apply-change','apply-status','reconcile-change'):
            p.add_argument('--draft',type=Path,required=True,help='Saved successful change.plan response (operator-private)')
        if name in ('apply-change','studio-change'):
            p.add_argument('--enable-sandbox-write',action='store_true',help='Explicitly allow this synthetic sandbox mutation after terminal review')
        if name=='propose-change':
            p.add_argument('question',help='Explicit synthetic PK, old and new values only')
            p.add_argument('--change-policy',type=Path,required=True)
            p.add_argument('--write-policy',type=Path,required=True)
            p.add_argument('--llm-url',default=DEFAULT_ENDPOINT)
            p.add_argument('--model',required=True)
            p.add_argument('--allow-metadata-to-model',action='store_true',help='Authorize sending the question and minimal metadata to the local model')
        if name=='ask':
            p.add_argument('question')
            p.add_argument('--table',action='append',help='Limit metadata sent to the model (up to four)')
            p.add_argument('--llm-url',default=DEFAULT_ENDPOINT)
            p.add_argument('--model',required=True)
            p.add_argument('--llm-timeout',type=int,default=DEFAULT_TIMEOUT_SECONDS,
                           help=f'Model HTTP timeout in seconds (1..{MAX_TIMEOUT_SECONDS}; default: {DEFAULT_TIMEOUT_SECONDS})')
            p.add_argument('--reasoning-effort',choices=sorted(REASONING_EFFORTS),
                           help='Request the selected server/model reasoning option; omitted by default')
            p.add_argument('--allow-metadata-to-model',action='store_true',help='Authorize question and metadata to the chosen loopback server')
            p.add_argument('--max-rows',type=int,default=100)
            p.add_argument('--timeout-ms',type=int,default=1500,
                           help='Database read timeout in milliseconds; independent of --llm-timeout')
            p.add_argument('--execute',action='store_true',help='Review plan and require interactive EXECUTE confirmation')
            p.add_argument('--repair-on-failure',action='store_true',help='Offer one explicit REPLAN and a second review after QUERY_FAILED; requires --execute')
    args=parser.parse_args(argv)
    try:
        if args.command=='init-studio-profiles':
            from .studio_profiles import init_profile_store
            init_profile_store(args.profile_db)
            print('Created separate local Studio profile store.',file=sys.stderr)
            return 0
        if args.command=='studio' and args.profile_db is not None:
            if args.engine!='sqlite' or any(v is not None for v in (args.db,args.allow_table,args.jdbc_jar,args.pgjdbc_jar,args.audit_db,args.source_key,args.glossary)):
                raise ValueError('Choose managed profiles or a direct source, not both')
            from .studio_connections import launch_manager
            from .studio_profiles import ProfileStore
            return launch_manager(ProfileStore(args.profile_db),enable_explain=args.enable_query_explain)
        if args.command=='studio' and args.enable_query_explain:
            raise ValueError('Use DBNAVI_RELATIONAL_READ=1 for direct-source explain')
        if args.command=='init-write-demo':
            init_write_demo(args.db)
            print('Created synthetic local write sandbox.',file=sys.stderr)
            return 0
        if args.command=='apply-change' and (not args.enable_sandbox_write or not sys.stdin.isatty()):
            raise NaviError('SQL_DENIED','Explicit sandbox write opt-in and interactive terminal required')
        if args.command=='write-history':
            print(encode(ChangeReviewStore(args.change_state_db).write_history(args.limit)).decode('ascii'))
            return 0
        if args.command=='init-change-store':
            init_change_store(args.change_state_db)
            print('Created separate local change review database.',file=sys.stderr)
            return 0
        if args.command=='review-change' and not sys.stdin.isatty():
            raise NaviError('INVALID_ARGUMENT','Interactive operator terminal required')
        if args.command=='diagnose':
            print(encode(classify_error(args.error_code)).decode('ascii'))
            return 0
        if args.command=='stats':
            print(encode(history_stats(AuditStore(args.audit_db).history(args.limit))).decode('ascii'))
            return 0
        if args.command=='analyze-plan':
            with args.response.open('rb') as fh:
                response=decode(fh.read(MAX_INPUT+1))
            if not isinstance(response,dict) or response.get('ok') is not True:
                raise NaviError('INVALID_ARGUMENT','Expected a successful explain response envelope')
            print(encode(analyze_explain(response.get('result'))).decode('ascii'))
            return 0
        if args.command=='init-audit':
            init_audit(args.audit_db)
            print('Created separate local audit database.',file=sys.stderr)
            return 0
        if args.command=='history':
            print(encode(AuditStore(args.audit_db).history(args.limit)).decode('ascii'))
            return 0
        if args.command=='init-demo':
            init_demo(args.db)
            print('Created synthetic demo database.',file=sys.stderr)
            return 0
        if args.command=='ask':
            if args.repair_on_failure and not args.execute:
                raise NaviError('INVALID_ARGUMENT','Repair requires --execute and a separate interactive review')
            if not args.allow_metadata_to_model:
                raise NaviError('INVALID_ARGUMENT','Use --allow-metadata-to-model to authorize this transfer')
            validate_model_controls(args.llm_timeout,args.reasoning_effort)
            if args.execute and not sys.stdin.isatty():
                raise NaviError('INVALID_ARGUMENT','Interactive terminal required for execution approval')
        if args.command=='propose-change' and (not args.allow_metadata_to_model or args.source_key is None):
            raise NaviError('INVALID_ARGUMENT','Proposal requires explicit model consent and a source key')
        if args.command=='studio-change' and (args.source_key is None or (args.engine=='sqlite' and args.allow_table!=['write_items'])):
            raise NaviError('SQL_DENIED','Studio change requires the explicit synthetic source key and write_items scope')
        jdbc_service=None
        if args.engine == 'sqlite':
            if not args.db or not args.allow_table or args.jdbc_jar or args.pgjdbc_jar:
                raise ValueError('SQLite requires --db and --allow-table')
            relational=os.environ.get('DBNAVI_RELATIONAL_READ','0')
            if relational not in ('0','1'):
                raise ValueError('Invalid relational profile setting')
            service=Service(SQLiteAdapter(args.db,args.allow_table,relational_read=relational=='1'))
        else:
            if not args.jdbc_jar or not args.pgjdbc_jar or args.db or args.allow_table:
                raise ValueError('JDBC requires both JAR paths and operator environment configuration')
            service=jdbc_service=JdbcService(args.jdbc_jar,args.pgjdbc_jar)
        if args.source_key is not None:
            service=ContextService(service,args.source_key)
        if args.glossary is not None:
            if args.source_key is None:
                raise ValueError('Glossary requires a configured source key')
            service=GlossaryService(service,Glossary.load(args.glossary,args.source_key))
        if args.audit_db is not None:
            # Never write audit records to the source database, including hard links.
            if args.engine=='sqlite' and args.db.exists() and args.audit_db.exists() and os.path.samefile(args.db,args.audit_db):
                raise ValueError('Audit database must be separate from source database')
            channel={'call':'cli','mcp-serve':'mcp','ask':'ai_cli','review-change':'cli','apply-change':'cli','apply-status':'cli','reconcile-change':'cli','propose-change':'cli','studio':'cli','studio-change':'cli'}[args.command]
            service=AuditedService(service,AuditStore(args.audit_db),channel)
        if args.command=='studio':
            from .studio import launch
            protected=tuple(path for path in (args.db,args.audit_db,args.glossary,
                                               args.jdbc_jar,args.pgjdbc_jar) if path is not None)
            return launch(service,protected_paths=protected)
        if args.command=='propose-change':
            policy=(SandboxPolicy.load(args.write_policy,args.source_key) if args.engine=='sqlite'
                    else postgres_apply.PostgresSandboxPolicy.load(args.write_policy,args.source_key,jdbc_service))
            planner=ChangePlanService(service,ChangePolicy.load(args.change_policy,args.source_key))
            agent=ChangeAgent(planner,policy,LocalChatModel(args.llm_url,args.model),args.db)
            result=agent.propose(args.question,allow_metadata_to_model=args.allow_metadata_to_model)
            print(encode(result).decode('ascii'))
            return 0
        write_policy=None
        if args.command in ('call','review-change','apply-change','apply-status','reconcile-change','studio-change'):
            if args.write_policy is not None:
                if args.source_key is None or args.change_state_db is None or args.change_policy is None:
                    raise ValueError('Write binding requires a configured synthetic source and both policies/state store')
                write_policy=(SandboxPolicy.load(args.write_policy,args.source_key) if args.engine=='sqlite'
                              else postgres_apply.PostgresSandboxPolicy.load(args.write_policy,args.source_key,jdbc_service))
            if args.change_state_db is not None and args.change_policy is None:
                raise ValueError('Change review requires an operator planning policy')
            if args.change_policy is not None:
                if args.source_key is None:
                    raise ValueError('Change planning requires a configured source key')
                service=ChangePlanService(service,ChangePolicy.load(args.change_policy,args.source_key))
                if args.change_state_db is not None:
                    state_path=args.change_state_db
                    for other in (args.db,args.audit_db):
                        if other is not None and other.exists() and state_path.exists() and os.path.samefile(other,state_path):
                            raise ValueError('Change review database must be separate')
                    binding=write_policy.bind(args.db) if write_policy is not None else None
                    service=ChangeReviewService(service,ChangeReviewStore(state_path),binding)
        if args.command=='studio-change':
            from .studio_change import StudioChange
            from .studio_change_panel import launch
            return launch(StudioChange(service,write_policy,args.db,enabled=args.enable_sandbox_write))
        if args.command in ('review-change','apply-change','apply-status','reconcile-change'):
            with args.draft.open('rb') as fh:
                saved=decode(fh.read(MAX_INPUT+1))
            if not isinstance(saved,dict) or saved.get('ok') is not True:
                raise ValueError('Expected successful change.plan response')
            if args.command=='reconcile-change':
                result=(reconcile_change(service,saved['result'],write_policy,args.db) if args.engine=='sqlite'
                        else postgres_apply.reconcile_change(service,saved['result'],write_policy))
                print(encode(result).decode('ascii'))
                return 0 if result['evidence']=='MATCHED' and result['status']['apply_state']=='APPLIED' else 1
            if args.command=='apply-status':
                result=(apply_status(service,saved['result'],write_policy,args.db) if args.engine=='sqlite'
                        else postgres_apply.apply_status(service,saved['result'],write_policy))
                print(encode(result).decode('ascii'))
                return 0
            if args.command=='apply-change':
                if args.engine=='sqlite':
                    result=apply_change(service,saved['result'],write_policy,args.db,frozenset(args.allow_table),
                                        sys.stdin,sys.stderr,enabled=args.enable_sandbox_write)
                else:
                    result=postgres_apply.apply_change(service,saved['result'],write_policy,
                                                       sys.stdin,sys.stderr,enabled=args.enable_sandbox_write)
                print(encode(result).decode('ascii'))
                return 0 if result['apply_state'] in ('APPLIED','CANCELLED') else 1
            result=service.review(saved['result'],sys.stdin,sys.stderr)
            print(encode(result).decode('ascii'))
            return 0 if result['state'] in ('APPROVED','REJECTED','APPROVAL_PENDING') else 1
        if args.command=='ask':
            model=LocalChatModel(args.llm_url,args.model,timeout=args.llm_timeout,
                                 reasoning_effort=args.reasoning_effort)
            agent=QueryAgent(service,model)
            proposal=agent.plan(args.question,args.table or (),
                args.max_rows,args.timeout_ms,allow_metadata_to_model=args.allow_metadata_to_model)
            result=review_execute(service,proposal,sys.stdin,sys.stderr) if args.execute else proposal
            if args.repair_on_failure:
                result=repair_once(agent,result,args.question,args.table or (),sys.stdin,sys.stderr,
                                   allow_metadata_to_model=args.allow_metadata_to_model)
            print(encode(result).decode('ascii'))
            return 1 if result['status'] in ('execution_failed','audit_failed') else 0
        if args.command=='mcp-serve':
            from .mcp_bridge import serve
            serve(service)
            return 0
        if args.request=='-': raw=sys.stdin.buffer.read(MAX_INPUT+1)
        else:
            with open(args.request,'rb') as f: raw=f.read(MAX_INPUT+1)
        request=decode(raw)
        response=service.call(request)
        try:
            output=encode(response)
        except (ValueError, TypeError, UnicodeError):
            response=error(request,'RESULT_LIMIT','Response cannot be encoded within wire limits')
            output=encode(response)
        print(output.decode('ascii'))
        return 0 if response['ok'] else 1
    except (ValueError, OSError, sqlite3.Error, NaviError, ImportError) as exc:
        # Do not echo file paths or connection details.
        if args.command in ('ask','propose-change'):
            code=exc.code if isinstance(exc,NaviError) else 'INVALID_ARGUMENT'
            message=exc.message if isinstance(exc,NaviError) else 'Invalid request or local configuration'
            print(json.dumps({'status':'error','error':{'code':code,'message':message}},ensure_ascii=True))
        elif args.command in ('studio','studio-change'):
            print('Studio could not start. Check the read-source configuration, Tkinter and desktop display.',file=sys.stderr)
        elif args.command=='call':
            print(json.dumps({'version':VERSION,'request_id':None,'ok':False,'error':{'code':'INVALID_ARGUMENT','message':'Invalid request or local configuration'}}))
        else:
            print('Command failed. Check local configuration, dependencies and whether the demo file already exists.',file=sys.stderr)
        return 2
