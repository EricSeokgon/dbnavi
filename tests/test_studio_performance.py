"""Performance controller tests: actual SQLite planning, never execute data SQL."""
import copy
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock,patch

from dbnavi.audit import AuditedService,AuditStore,init_audit
from dbnavi.cli import init_demo,main
from dbnavi.core import NaviError,Service,SQLiteAdapter
from dbnavi.studio_client import StudioClient
from dbnavi.studio_erd import build_diagram
from dbnavi.studio_performance import (StudioPerformance,count_template,parse_request,
                                      snapshot,compare)
from dbnavi.studio_profiles import ProfileStore,init_profile_store,probe_profile
from dbnavi.wire import JdbcService

ROOT=Path(__file__).resolve().parents[1]

class PerformanceTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name);self.path=self.root/'demo.sqlite';init_demo(self.path)
        self.adapter=SQLiteAdapter(self.path,['customers','orders'],relational_read=True)
        self.core=Service(self.adapter)
        self.backend=Mock(wraps=self.core)
        self.client=StudioClient(self.backend);self.client.refresh()
        self.p=StudioPerformance(self.client)
        self.params=json.loads((ROOT/'spec/extensions/query-explain/sqlite.example.json').read_text())['params']
        self.backend.reset_mock()

    def explain(self,params=None):
        return self.p.explain(json.dumps(self.params if params is None else params))

    def test_disabled_by_default(self):
        c=StudioClient(Service(SQLiteAdapter(self.path,['orders'])))
        c.refresh();p=StudioPerformance(c)
        self.assertFalse(p.enabled)
        with self.assertRaises(NaviError) as cm:p.explain('{}')
        self.assertEqual(cm.exception.code,'METHOD_UNSUPPORTED')
        self.assertIsNone(p.current)

    def test_real_explain_only_and_no_aggregate_execution(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("UPDATE orders SET amount='not numeric' WHERE id=1")
        before=self.path.read_bytes()
        result=self.explain()
        self.assertEqual(self.path.read_bytes(),before)
        self.assertFalse(result.native['execution_performed'])
        self.assertFalse(result.native['analyze'])
        self.assertTrue(result.lines)
        self.assertNotIn('not numeric',str(result.native))
        self.assertEqual(result.hierarchy,'sqlite_native_parent_ids')
        self.assertEqual([x.args[0]['method'] for x in self.backend.call.call_args_list],
                         ['capabilities.get','schema.list','schema.describe','schema.describe','query.explain'])
        self.assertFalse(result.diagnostics['actual_runtime_measured'])
        self.assertFalse(result.diagnostics['index_creation_performed'])

    def test_templates_use_selected_declared_fk(self):
        g=build_diagram(self.client,['customers','orders'])
        rel=g.relationships[0]
        p=count_template(rel.source,rel)
        self.assertEqual(p['join']['pairs'],[{'from_column':'customer_id','to_column':'id'}])
        self.assertEqual(self.explain(p).native['dialect'],'sqlite')
        self.assertIsNone(count_template('orders')['join'])
        with self.assertRaises(NaviError):count_template('customers',rel)

    def test_raw_sql_analyze_duplicate_fields_and_limits_denied(self):
        for text in ('EXPLAIN ANALYZE SELECT id FROM orders','{"table":"orders","table":"customers"}',
                     json.dumps({**self.params,'sql':'UPDATE orders SET amount=0'}),
                     json.dumps({**self.params,'analyze':True}),
                     json.dumps({**self.params,'max_rows':201}),
                     json.dumps({**self.params,'timeout_ms':5001}),
                     'x'*32769):
            with self.subTest(text=text[:100]),self.assertRaises(NaviError):self.p.explain(text)
        self.backend.call.assert_not_called()

    def test_hidden_table_and_fk_tampering_fail_closed(self):
        with self.assertRaises(NaviError):self.explain(count_template('private_notes'))
        self.backend.call.assert_not_called()
        p=copy.deepcopy(self.params);p['join']['pairs'][0]['from_column']='id'
        with self.assertRaises(NaviError):self.explain(p)
        self.assertNotIn('query.explain',[x.args[0]['method'] for x in self.backend.call.call_args_list])

    def test_visibility_and_capability_rechecked_before_dispatch(self):
        self.adapter.allowed=frozenset(['orders'])
        with self.assertRaises(NaviError):self.explain()
        self.adapter.allowed=frozenset(['orders','customers'])
        self.adapter.relational_enabled=False
        with self.assertRaises(NaviError):self.explain()
        self.assertNotIn('query.explain',[x.args[0]['method'] for x in self.backend.call.call_args_list])
        self.assertIsNone(self.p.current)

    def test_snapshot_hierarchy_and_malformed_result(self):
        native=self.explain().native
        s=snapshot(self.params,{**native,'rows':[[8,0,0,'SCAN l'],[9,8,0,'SEARCH r USING INTEGER PRIMARY KEY (rowid=?)']],
                       'row_count':2},'sqlite')
        self.assertEqual(s.lines[1].parent,0)
        s=snapshot(self.params,{**native,'rows':[[8,9,0,'SCAN l'],[9,8,0,'SCAN r']],
                       'row_count':2},'sqlite')
        self.assertEqual(s.hierarchy,'flat_unresolved_parent_ids')
        self.assertTrue(all(line.parent is None for line in s.lines))
        for r in ({**native,'execution_performed':True},{**native,'analyze':True},
                  {**native,'row_count':999},{**native,'elapsed_ms':True},
                  {**native,'rows':[[8,0,0,'SCAN l'],[8,0,0,'SCAN r']],'row_count':2}):
            with self.assertRaises(NaviError):snapshot(self.params,r,'sqlite')

    def test_postgres_text_tree_heuristic(self):
        result={'profile':'query-explain/0.1-draft','source_id':'local','dialect':'postgresql',
                'plan_format':'postgresql_explain_text','analyze':False,'execution_performed':False,
                'columns':[{'name':'QUERY PLAN'}],
                'rows':[['Limit  (cost=0.00..1.00 rows=1 width=8)'],
                        ['  ->  Nested Loop  (cost=0.00..1.00 rows=1 width=8)'],
                        ['        ->  Seq Scan on orders  (cost=0.00..1.00 rows=1 width=8)'],
                        ['              Filter: (id = 1)'],
                        ['        ->  Index Scan using customers_pkey on customers  (cost=0.00..1.00 rows=1 width=8)'],
                        ['              Index Cond: (id = orders.customer_id)']],
                'row_count':6,'truncated':False,'elapsed_ms':1}
        s=snapshot(self.params,result,'postgresql')
        self.assertEqual(s.hierarchy,'postgresql_text_indentation_heuristic')
        self.assertEqual([n.parent for n in s.lines],[None,0,1,2,1,4])
        self.assertEqual(s.diagnostics['node_counts']['join'],1)
        self.assertEqual(s.diagnostics['node_counts']['index_access'],1)
        self.assertFalse(s.diagnostics['actual_runtime_measured'])

    def test_baseline_comparison_is_not_performance_ranking(self):
        self.explain(count_template('orders'));self.p.pin()
        before=self.p.baseline
        p=count_template('orders')
        p['filters']=[{'column':{'table':'orders','column':'id'},'op':'=','value':1}]
        self.explain(p)
        d=self.p.comparison()
        self.assertIs(self.p.baseline,before)
        self.assertFalse(d['same_request'])
        self.assertFalse(d['runtime_comparison_performed'])
        self.assertIsNone(d['recommended_winner'])
        self.assertEqual(len(d['node_counts']),6)
        with self.assertRaises(NaviError):self.p.explain('invalid')
        self.assertIsNone(self.p.current)
        with self.assertRaises(NaviError):self.p.comparison()
        self.p.reset()
        self.assertIsNone(self.p.baseline)

    def test_audit_statistics_separates_read_and_explain(self):
        path=self.root/'audit.sqlite';init_audit(path)
        store=AuditStore(path)
        c=StudioClient(AuditedService(self.core,store,'cli'));c.refresh()
        p=StudioPerformance(c)
        c.query('SELECT id FROM orders')
        p.explain(json.dumps(count_template('orders')))
        with self.assertRaises(NaviError):c.query('DELETE FROM orders')
        data=p.statistics()
        self.assertEqual(data['window_event_count'],3)
        self.assertEqual(data['reads']['event_count'],2)
        self.assertEqual(data['reads']['success_rate_percent'],50.0)
        self.assertEqual(data['explain']['event_count'],1)
        self.assertEqual(data['explain']['latency_kind'],'host_elapsed_ms')
        self.assertIn('not_source_scoped',data['scope'])
        self.assertNotIn('SELECT',json.dumps(data))
        with self.assertRaises(NaviError):self.p.statistics()

    def test_managed_explicit_opt_in_not_persisted(self):
        path=self.root/'profiles.sqlite';init_profile_store(path)
        store=ProfileStore(path)
        p=store.save({'name':'demo','engine':'sqlite','db':str(self.path),'allow_tables':['orders']})
        with patch.dict(os.environ,{'DBNAVI_RELATIONAL_READ':'1'}):
            self.assertFalse(probe_profile(store,p).explain_available)
            client=probe_profile(store,p,enable_explain=True)
            self.assertTrue(client.explain_available)
            self.assertTrue(StudioPerformance(client).explain(json.dumps(count_template('orders'))).lines)
        self.assertEqual(store.current(p).config,p.config)
        self.assertNotIn(b'DBNAVI_RELATIONAL_READ',path.read_bytes())

    def test_isolated_jdbc_flag_and_managed_cli_gate(self):
        wire=self.root/'wire.jar';wire.touch()
        driver=self.root/'pg.jar';driver.touch()
        cfg={'DBNAVI_JDBC_URL':'jdbc:postgresql://127.0.0.1:5432/dbnavi_test',
             'DBNAVI_DB_USER':'reader','DBNAVI_DB_PASSWORD':'secret',
             'DBNAVI_DB_SCHEMA':'dbnavi_demo','DBNAVI_ALLOWED_TABLES':'orders'}
        with patch.dict(os.environ,{'DBNAVI_RELATIONAL_READ':'1','DBNAVI_WRITE_DB_PASSWORD':'writer'}):
            self.assertNotIn('DBNAVI_RELATIONAL_READ',JdbcService(wire,driver,read_config=cfg)._environment())
            env=JdbcService(wire,driver,read_config={**cfg,'DBNAVI_RELATIONAL_READ':'1'})._environment()
            self.assertEqual(env['DBNAVI_RELATIONAL_READ'],'1')
            self.assertNotIn('DBNAVI_WRITE_DB_PASSWORD',env)
            with self.assertRaises(ValueError):JdbcService(wire,driver,read_config={**cfg,'DBNAVI_RELATIONAL_READ':'yes'})
        path=self.root/'profiles.sqlite';init_profile_store(path)
        with patch('dbnavi.studio_connections.launch_manager',return_value=0) as launch:
            self.assertEqual(main(['studio','--profile-db',str(path),'--enable-query-explain']),0)
            self.assertIs(launch.call_args.kwargs['enable_explain'],True)
