"""Studio controller contract tests, independent of Tk/display."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from dbnavi.audit import AuditStore, AuditedService, init_audit
from dbnavi.cli import init_demo, main
from dbnavi.core import NaviError, SQLiteAdapter, Service, VERSION
from dbnavi.studio_client import (StudioClient, display_cell, display_text,
                                  parse_parameters, public_error)

class StudioTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'demo.sqlite'
        init_demo(self.db)
        self.core=Service(SQLiteAdapter(self.db,['customers','orders']))
        self.service=Mock(wraps=self.core)
        self.client=StudioClient(self.service)

    def refresh(self):
        return self.client.refresh()

    def test_discovery_and_visible_metadata(self):
        dialect,objects=self.refresh()
        self.assertEqual(dialect,'sqlite')
        self.assertEqual([o.name for o in objects],['customers','orders'])
        info=self.client.describe('orders')
        self.assertEqual([c.name for c in info.columns],['id','customer_id','amount'])
        self.assertEqual(info.columns[0].pk_position,1)
        self.assertEqual(info.foreign_keys,((0,0,'customer_id','customers','id'),))
        with self.assertRaises(NaviError): self.client.describe('private_notes')
        methods=[c.args[0]['method'] for c in self.service.call.call_args_list]
        self.assertEqual(methods,['capabilities.get','schema.list','schema.describe'])

    def test_metadata_template_no_query(self):
        self.refresh()
        info=self.client.describe('orders')
        before=len(self.service.call.call_args_list)
        self.assertEqual(self.client.select_template(info),'SELECT "id", "customer_id", "amount"\nFROM "orders"')
        self.assertEqual(len(self.service.call.call_args_list),before)

    def test_bound_query_and_truncation(self):
        self.refresh()
        grid=self.client.query('SELECT id,amount FROM orders WHERE customer_id=? ORDER BY id','[1]',1,1500)
        self.assertEqual(grid.columns,('id','amount'))
        self.assertEqual(grid.rows,(('1','12000'),))
        self.assertEqual(grid.row_count,1)
        self.assertTrue(grid.truncated)
        self.assertEqual(self.service.call.call_args.args[0]['params']['parameters'],[1])
        grid=self.client.query('SELECT name FROM customers WHERE id=?','[1]')
        self.assertEqual(grid.rows,(('"Demo A"',),))

    def test_read_policy_and_no_source_mutation(self):
        self.refresh()
        before=self.db.read_bytes()
        for sql in ('DELETE FROM customers','UPDATE customers SET name=\'changed\'',
                    'SELECT note FROM private_notes','ATTACH DATABASE \'other.sqlite\' AS extra'):
            with self.subTest(sql=sql),self.assertRaises(NaviError):
                self.client.query(sql)
        self.assertEqual(before,self.db.read_bytes())
        with self.assertRaises(NaviError):
            self.client._call('change.apply',{})
        self.assertNotIn('change.apply',[c.args[0]['method'] for c in self.service.call.call_args_list])

    def test_failed_refresh_clears_previous_snapshot(self):
        self.refresh()
        self.service.call.side_effect=RuntimeError('private path')
        with self.assertRaises(RuntimeError):self.refresh()
        self.assertIsNone(self.client.dialect)
        self.assertEqual(self.client.objects,())
        with self.assertRaises(NaviError):self.client.query('SELECT 1')

    def test_reject_non_read_capabilities(self):
        def unsafe(req):
            r=self.core.call(req)
            if req['method']=='capabilities.get':
                r['result']['write_supported']=True
            return r
        self.service.call.side_effect=unsafe
        with self.assertRaises(NaviError):self.refresh()
        self.assertEqual([c.args[0]['method'] for c in self.service.call.call_args_list],['capabilities.get'])

    def test_result_envelope_and_grid_validation(self):
        self.refresh()
        def tamper(req):
            r=self.core.call(req)
            r['result']['rows']=[['one','two']]
            return r
        with patch.object(self.service,'call',side_effect=tamper):
            with self.assertRaises(NaviError):self.client.query('SELECT id FROM orders',max_rows=1)
        def wrong(req):
            r=self.core.call(req)
            r['request_id']='wrong'
            return r
        with patch.object(self.service,'call',side_effect=wrong):
            with self.assertRaises(NaviError):self.client.describe('orders')

    def test_limits_and_bind_values_rejected_before_dispatch(self):
        self.refresh()
        before=len(self.service.call.call_args_list)
        for kwargs in ({'parameters_json':'{"secret":"value"}'},{'parameters_json':'[NaN]'},
                       {'parameters_json':'[[]]'},{'parameters_json':'[9223372036854775808]'},
                       {'max_rows':201},{'max_rows':True},{'timeout_ms':5001}):
            with self.subTest(kwargs=kwargs),self.assertRaises(NaviError):
                self.client.query('SELECT id FROM orders',**kwargs)
        self.assertEqual(before,len(self.service.call.call_args_list))
        self.assertEqual(parse_parameters('[null,1,1.5,true,"x"]'),[None,1,1.5,True,'x'])

    def test_display_exact_types_and_controls(self):
        self.assertEqual(display_cell(None),'null')
        self.assertEqual(display_cell('null'),'"null"')
        self.assertEqual(display_cell(''), '""')
        self.assertEqual(display_cell({'type':'int64','value':'9007199254740993'}),
                         '{"type":"int64","value":"9007199254740993"}')
        self.assertIn('[clipped]',display_cell('x'*600))
        self.assertEqual(display_text('a\u202eb\x00c'),'a\\u202eb\\u0000c')
        self.assertNotIn('private path',public_error(RuntimeError('private path')))
        self.assertNotIn('private sql',public_error(NaviError('SQL_DENIED','private sql')))

    def test_audit_wrapper_still_used(self):
        path=self.db.parent/'audit.sqlite'
        init_audit(path)
        store=AuditStore(path)
        client=StudioClient(AuditedService(self.core,store,'cli'))
        client.refresh()
        client.query('SELECT id FROM orders')
        with self.assertRaises(NaviError):client.query('DELETE FROM orders')
        events=store.history()['events']
        self.assertEqual([e['status'] for e in events],['denied','succeeded'])
        self.assertNotIn('DELETE',json.dumps(events))

    def test_cli_launch_and_no_write_flags(self):
        args=['studio','--db',str(self.db),'--allow-table','customers']
        with patch('dbnavi.studio.launch',return_value=0) as launch:
            self.assertEqual(main(args),0)
            service=launch.call_args.args[0]
            self.assertEqual(launch.call_args.kwargs['protected_paths'],(self.db,))
            self.assertEqual(StudioClient(service).refresh()[1][0].name,'customers')
        with patch.object(sys,'stderr',io.StringIO()),self.assertRaises(SystemExit):
            main([*args,'--enable-sandbox-write'])

    def test_local_file_protection_keeps_session_paths_without_dispatch(self):
        self.service.reset_mock()
        with patch('os.getcwd',return_value=str(self.db.parent)):
            client=StudioClient(self.service,protected_paths=(self.db.name,))
        self.assertEqual(client.protected_paths,(self.db.resolve(),))
        self.service.call.assert_not_called()
