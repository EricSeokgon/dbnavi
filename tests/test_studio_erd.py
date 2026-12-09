"""Metadata-only diagram and explorer contract tests."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock,patch

from dbnavi.cli import init_demo
from dbnavi.core import NaviError,Service,SQLiteAdapter
from dbnavi.studio_client import StudioClient,ObjectInfo
from dbnavi.studio_erd import build_diagram,filter_objects,layout_diagram

class DiagramTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'demo.sqlite';init_demo(self.path)
        self.adapter=SQLiteAdapter(self.path,['customers','orders'])
        self.service=Service(self.adapter)
        self.backend=Mock(wraps=self.service)
        self.client=StudioClient(self.backend)
        self.client.refresh()

    def fixture(self,sql,allowed):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.executescript(sql)
        self.adapter.allowed=frozenset(allowed)
        self.client.refresh()

    def test_search_names_and_schema_only(self):
        self.assertEqual([o.name for o in filter_objects(self.client.objects,' ORD ')],['orders'])
        self.assertEqual(len(filter_objects(self.client.objects,'MAIN')),2)
        self.assertEqual([o.name for o in filter_objects(self.client.objects,'main.cust')],['customers'])
        self.assertEqual(filter_objects(self.client.objects,'private_notes'),())
        self.assertEqual(filter_objects(self.client.objects,'missing'),())
        with self.assertRaises(NaviError):filter_objects(self.client.objects,'x'*513)

    def test_declared_fk_graph_no_rows_and_deterministic_layout(self):
        before=self.path.read_bytes()
        self.backend.reset_mock()
        with patch.object(self.adapter,'query',side_effect=AssertionError('no row access')):
            g=build_diagram(self.client,['orders','customers'])
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual([t.object.name for t in g.tables],['customers','orders'])
        self.assertEqual(len(g.relationships),1)
        r=g.relationships[0]
        self.assertEqual((r.source,r.target,r.pairs),('orders','customers',(('customer_id','id'),)))
        self.assertFalse(r.implicit_target)
        self.assertEqual(g.snapshot_consistency,'not_guaranteed')
        self.assertEqual(g.omitted_constraints,0)
        methods=[x.args[0]['method'] for x in self.backend.call.call_args_list]
        self.assertEqual(methods,['capabilities.get','schema.list','schema.describe','schema.describe','capabilities.get','schema.list'])
        nodes,edges,bounds=layout_diagram(g)
        self.assertEqual(layout_diagram(g),(nodes,edges,bounds))
        self.assertEqual(len(nodes),2);self.assertEqual(len(edges),1)
        self.assertGreater(nodes[1].y,nodes[0].y+nodes[0].height)
        self.assertGreater(bounds[2],nodes[0].x+nodes[0].width)

    def test_filtered_subset_and_hidden_table_no_inference(self):
        self.backend.reset_mock()
        g=build_diagram(self.client,['orders'])
        self.assertEqual(g.relationships,())
        self.assertEqual(g.omitted_constraints,1)
        self.assertEqual([x.args[0]['params']['name'] for x in self.backend.call.call_args_list
                          if x.args[0]['method']=='schema.describe'],['orders'])
        with self.assertRaises(NaviError):build_diagram(self.client,['private_notes'])
        self.adapter.allowed=frozenset(['orders'])
        self.client.refresh()
        g=build_diagram(self.client,['orders'])
        self.assertEqual(g.omitted_constraints,0)
        self.assertEqual(g.relationships,())

    def test_composite_self_and_implicit_fk_preserved(self):
        self.fixture("""
          CREATE TABLE p(a INTEGER,b INTEGER,PRIMARY KEY(b,a));
          CREATE TABLE c(x INTEGER,y INTEGER,FOREIGN KEY(x,y) REFERENCES p(b,a));
          CREATE TABLE imp(x INTEGER,y INTEGER,FOREIGN KEY(x,y) REFERENCES p);
          CREATE TABLE selfref(id INTEGER PRIMARY KEY,parent INTEGER REFERENCES selfref(id));
        """,['p','c','imp','selfref'])
        g=build_diagram(self.client,['p','c','imp','selfref'])
        by={r.source:r for r in g.relationships}
        self.assertEqual(by['c'].pairs,(('x','b'),('y','a')))
        self.assertEqual(by['imp'].pairs,(('x',None),('y',None)))
        self.assertTrue(by['imp'].implicit_target)
        self.assertEqual(by['selfref'].target,'selfref')
        self.assertEqual(by['selfref'].pairs,(('parent','id'),))
        nodes,edges,_=layout_diagram(g)
        self.assertEqual(len(edges),3)
        loop=edges[next(i for i,r in enumerate(g.relationships) if r.source=='selfref')]
        self.assertNotEqual(loop.points[1],loop.points[-1])

    def test_multiple_constraints_distinct_source_ids(self):
        self.fixture("""
          CREATE TABLE parent(id INTEGER PRIMARY KEY);
          CREATE TABLE child(id INTEGER PRIMARY KEY,
             a INTEGER REFERENCES parent(id),b INTEGER REFERENCES parent(id));
          CREATE TABLE other(a INTEGER REFERENCES parent(id));
        """,['parent','child','other'])
        g=build_diagram(self.client,['parent','child','other'])
        self.assertEqual(len(g.relationships),3)
        self.assertEqual(len({(r.source,r.constraint_id) for r in g.relationships}),3)
        self.assertEqual({r.pairs[0][0] for r in g.relationships if r.source=='child'},{'a','b'})

    def test_reject_malformed_fk_metadata(self):
        for alteration in ('missing_target','duplicate_position','nonzero_position','mixed_target'):
            def backend(request):
                r=self.service.call(request)
                if request['method']=='schema.describe' and request['params']['name']=='orders':
                    f=r['result']['foreign_keys']
                    if alteration=='missing_target':
                        f[0]['to_column']='not_a_column'
                    elif alteration=='duplicate_position':
                        f.append(dict(f[0]))
                    elif alteration=='nonzero_position':
                        f[0]['position']=2
                    else:
                        f.append({**f[0],'position':1,'from_column':'amount','to_table':'orders'})
                return r
            with self.subTest(alteration=alteration),patch.object(self.backend,'call',side_effect=backend):
                with self.assertRaises(NaviError):build_diagram(self.client,['customers','orders'])

    def test_revoked_visibility_during_collection(self):
        count=0
        def backend(request):
            nonlocal count
            if request['method']=='schema.list':
                count+=1
                if count==2:
                    self.adapter.allowed=frozenset(['orders'])
            return self.service.call(request)
        with patch.object(self.backend,'call',side_effect=backend):
            with self.assertRaises(NaviError) as cm:
                build_diagram(self.client,['customers','orders'])
        self.assertEqual(cm.exception.code,'OBJECT_NOT_FOUND')
        self.assertEqual([o.name for o in self.client.objects],['customers','orders'])

    def test_scope_and_collection_budget(self):
        self.backend.reset_mock()
        for selection in ([],['orders','orders'],['orders']*13,'orders',['private_notes']):
            with self.assertRaises(NaviError):build_diagram(self.client,selection)
        self.backend.call.assert_not_called()
        with patch('dbnavi.studio_erd.time.monotonic',side_effect=[0,45]):
            with self.assertRaises(NaviError) as cm:build_diagram(self.client,['orders'])
        self.assertEqual(cm.exception.code,'QUERY_TIMEOUT')

    def test_column_and_relationship_budget(self):
        with patch('dbnavi.studio_erd.MAX_GRAPH_COLUMNS',1):
            with self.assertRaises(NaviError) as cm:build_diagram(self.client,['orders','customers'])
            self.assertEqual(cm.exception.code,'RESULT_LIMIT')
        with patch('dbnavi.studio_erd.MAX_RELATIONSHIPS',0):
            with self.assertRaises(NaviError) as cm:build_diagram(self.client,['orders','customers'])
            self.assertEqual(cm.exception.code,'RESULT_LIMIT')

    def test_malformed_pk_positions(self):
        def backend(request):
            r=self.service.call(request)
            if request['method']=='schema.describe':
                r['result']['columns'][0]['primary_key_position']=2
            return r
        with patch.object(self.backend,'call',side_effect=backend):
            with self.assertRaises(NaviError):build_diagram(self.client,['orders'])
