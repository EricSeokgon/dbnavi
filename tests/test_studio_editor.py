"""SQL presentation helpers and tab-state isolation; no new execution policy."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock

from dbnavi.cli import init_demo
from dbnavi.core import NaviError, SQLiteAdapter, Service
from dbnavi.studio_client import StudioClient, QueryGrid, display_cell
from dbnavi.studio_editor import (EditorTabs, MAX_TABS, lex, normalize_keywords,
                                  completion_options, validate_input, visible_rows)
from dbnavi.studio_sql_files import read_sql_file


class EditorTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)/'demo.sqlite'
        init_demo(self.path)
        self.backend=Mock(wraps=Service(SQLiteAdapter(self.path,['customers','orders'])))
        self.client=StudioClient(self.backend)
        self.client.refresh()
        self.table=self.client.describe('orders')

    def test_highlight_opaque_literals_and_comments(self):
        sql="select 'from ''where''', \"select\", 12, ? from orders -- select\n/* where */"
        spans,safe=lex(sql)
        self.assertTrue(safe)
        words=[sql[t.start:t.end] for t in spans if t.kind=='keyword']
        self.assertEqual(words,['select','from'])
        self.assertEqual([sql[t.start:t.end] for t in spans if t.kind=='string'],["'from ''where'''"])
        self.assertEqual([sql[t.start:t.end] for t in spans if t.kind=='comment'],['-- select','/* where */'])

    def test_normalization_preserves_literals_comments_and_binds(self):
        sql="select 'from ''where''', \"select\", amount from orders\nwhere customer_id=? and amount>=? -- order by"
        expected="SELECT 'from ''where''', \"select\", amount FROM orders\nWHERE customer_id=? AND amount>=? -- order by"
        self.assertEqual(normalize_keywords(sql),expected)
        self.assertEqual(normalize_keywords(expected),expected)
        self.assertEqual(normalize_keywords(sql).count('?'),2)
        self.backend.reset_mock()
        self.assertEqual(normalize_keywords('select 1'),'SELECT 1')
        self.backend.call.assert_not_called()

    def test_ambiguous_lexical_syntax_is_not_formatted(self):
        cases=["select 'unterminated","select $$ from $$","select $x$select$x$",
               "select E'a\\'b'","select /* outer /* nested */ text */ 1",
               "select :where","select 1::integer","select -- comment\r from orders",
               "select U&'a'","select abc$def from orders"]
        for sql in cases:
            with self.subTest(sql=sql),self.assertRaises(NaviError):
                normalize_keywords(sql)

    def test_completion_uses_only_visible_objects_and_selected_columns(self):
        sql='select * from ord'
        self.backend.reset_mock()
        start,values=completion_options(sql,len(sql),self.client.objects,None,'sqlite')
        self.assertEqual(sql[start:],'ord')
        self.assertEqual(values,('"orders"',))
        self.assertEqual(completion_options('select am',9,self.client.objects,self.table,'postgresql')[1],('amount',))
        self.assertEqual(completion_options('select pri',10,self.client.objects,self.table,'sqlite')[1],())
        self.assertEqual(completion_options('select am',9,self.client.objects,None,'sqlite')[1],())
        self.backend.call.assert_not_called()

    def test_completion_refuses_opaque_qualified_or_middle_positions(self):
        for sql in ("select 'ord","select \"ord","select -- ord","select t.ord","select $x$ord$x$"):
            self.assertEqual(completion_options(sql,len(sql),self.client.objects,self.table,'sqlite')[1],())
        sql='select orders'
        self.assertEqual(completion_options(sql,10,self.client.objects,self.table,'sqlite')[1],())

    def test_input_check_not_execution_authorization(self):
        self.backend.reset_mock()
        self.assertEqual(validate_input('select id from orders','[]','2','1500'),(2,1500))
        # Local validation is explicitly not a SQL parser or authorization gate.
        self.assertEqual(validate_input('DELETE FROM orders','[]','2','1500'),(2,1500))
        self.backend.call.assert_not_called()
        before=self.path.read_bytes()
        with self.assertRaises(NaviError) as cm:self.client.query('DELETE FROM orders')
        self.assertEqual(cm.exception.code,'SQL_DENIED')
        self.assertEqual(before,self.path.read_bytes())

    def test_input_limits_and_invalid_bind_values(self):
        cases=[('', '[]','1','1500'),('x'*16385,'[]','1','1500'),
               ('select 1','[NaN]','1','1500'),('select 1','{}','1','1500'),
               ('select 1','[]','201','1500'),('select 1','[]',True,'1500'),
               ('select 1','[]','1','5001')]
        for args in cases:
            with self.subTest(args=args),self.assertRaises(NaviError):validate_input(*args)

    def test_tabs_independent_and_bounded(self):
        tabs=EditorTabs();a=tabs.tabs[0]
        a.sql='select id from orders';a.parameters='[1]';a.rows='1'
        a.grid=self.client.query('SELECT id FROM orders',max_rows=1)
        b=tabs.add()
        self.assertEqual(b.sql,'');self.assertEqual(b.parameters,'[]');self.assertIsNone(b.grid)
        b.sql='select name from customers';b.grid=self.client.query('SELECT name FROM customers')
        while len(tabs.tabs)<MAX_TABS:tabs.add()
        with self.assertRaises(NaviError):tabs.add()
        self.assertEqual(a.rows,'1')
        tabs.clear_results()
        self.assertTrue(all(t.grid is None for t in tabs.tabs))
        self.assertEqual(a.sql,'select id from orders')
        self.assertEqual(b.sql,'select name from customers')
        for t in list(tabs.tabs)[1:]:tabs.remove(t)
        with self.assertRaises(NaviError):tabs.remove(a)

    def test_result_sort_exact_large_numbers_and_null(self):
        values=[None, {'type':'int64','value':'9007199254740993'},
                {'type':'int64','value':'9007199254740992'}, 2,10,
                {'type':'decimal','value':'2.01','scale':2}]
        g=QueryGrid(('value',),tuple((display_cell(x),) for x in values),len(values),False,1)
        self.assertEqual(visible_rows(g,column=0),tuple((display_cell(values[i]),) for i in [3,5,4,2,1,0]))
        self.assertEqual(visible_rows(g,column=0,descending=True),tuple((display_cell(values[i]),) for i in [0,1,2,4,5,3]))
        self.assertEqual(g.rows[0],('null',))

    def test_file_baseline_is_per_tab_and_survives_result_clear(self):
        target=self.path.parent/'주문.sql'
        target.write_bytes('SELECT id FROM orders'.encode('utf-8'))
        sql,snapshot=read_sql_file(target)
        tabs=EditorTabs();a=tabs.tabs[0]
        self.assertFalse(a.dirty)
        a.sql=a.saved_sql=sql;a.file_snapshot=snapshot
        a.parameters='[1]';a.rows='2'
        self.assertFalse(a.dirty)
        self.assertEqual(a.title,'주문.sql')
        a.sql+=' ORDER BY id'
        self.assertTrue(a.dirty)
        self.assertEqual(a.title,'주문.sql *')
        b=tabs.add();b.sql='SELECT amount FROM orders'
        self.assertTrue(b.dirty);self.assertIsNone(b.file_snapshot)
        tabs.clear_results()
        self.assertIs(a.file_snapshot,snapshot)
        self.assertEqual(a.saved_sql,sql)
        self.assertTrue(a.dirty)
        a.sql=sql
        self.assertFalse(a.dirty)
        self.assertTrue(b.dirty)

    def test_result_filter_only_returned_display_cells(self):
        g=QueryGrid(('id','label'),(('2','"Demo B"'),('1','"Demo A"'),('3','"LONG … [clipped]"')),3,True,2)
        self.backend.reset_mock()
        self.assertEqual(visible_rows(g,'demo',0), (('1','"Demo A"'),('2','"Demo B"')))
        self.assertEqual(visible_rows(g,'clipped'),(('3','"LONG … [clipped]"'),))
        self.assertEqual(visible_rows(g,'private'),())
        with self.assertRaises(NaviError):visible_rows(g,'x'*513)
        self.assertTrue(g.truncated)
        self.backend.call.assert_not_called()
