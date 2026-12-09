"""Metadata-only FK graph for a bounded visible subset; no inferred relations."""
from __future__ import annotations

from dataclasses import dataclass
import time

from .core import NaviError
from .studio_client import StudioClient, ObjectInfo, TableInfo, unavailable, limit

MAX_TABLES=12
MAX_GRAPH_COLUMNS=384
MAX_RELATIONSHIPS=64
MAX_PAIRS=192
COLLECTION_SECONDS=45


@dataclass(frozen=True)
class Relationship:
    source: str
    target: str
    constraint_id: int
    pairs: tuple[tuple[str,str|None],...]

    @property
    def implicit_target(self):
        return any(b is None for _,b in self.pairs)


@dataclass(frozen=True)
class Diagram:
    tables: tuple[TableInfo,...]
    relationships: tuple[Relationship,...]
    omitted_constraints: int
    snapshot_consistency: str='not_guaranteed'


def filter_objects(objects,search):
    if not isinstance(search,str) or len(search)>512 or '\x00' in search:
        raise NaviError('INVALID_ARGUMENT','Invalid explorer search')
    term=search.strip().casefold()
    return tuple(o for o in objects if term in o.name.casefold()
                 or term in (o.schema or '').casefold()
                 or term in ((o.schema or '')+'.'+o.name).casefold())


def _valid_pk(table):
    positions=sorted(c.pk_position for c in table.columns if c.pk_position)
    if positions!=list(range(1,len(positions)+1)):
        raise unavailable()


def build_diagram(client,names):
    """Refresh authorization; collect only selected table metadata.

    Each schema call is independent. No transactional schema snapshot or
    inferred cardinality. A change between calls may still be undetected.
    """
    if not isinstance(client,StudioClient) or client.dialect is None:
        raise unavailable()
    if not isinstance(names,(tuple,list)) or not names or len(names)>MAX_TABLES:
        raise NaviError('INVALID_ARGUMENT','Select 1–12 visible tables for the diagram')
    if any(not isinstance(n,str) or not n for n in names) or len(set(names))!=len(names):
        raise NaviError('INVALID_ARGUMENT','Invalid diagram selection')
    previous={o.name:o for o in client.objects}
    if not set(names)<=previous.keys():
        raise NaviError('OBJECT_NOT_FOUND','Diagram selection is not visible')
    deadline=time.monotonic()+COLLECTION_SECONDS
    def check_time():
        if time.monotonic()>=deadline:
            raise NaviError('QUERY_TIMEOUT','Diagram metadata collection budget exceeded')
    # Independent temporary controller keeps the current workspace snapshot
    # untouched on failure and reuses the same read-only configured service.
    fresh=StudioClient(client.service)
    check_time()
    dialect,objects=fresh.refresh()
    check_time()
    current={o.name:o for o in objects}
    if dialect!=client.dialect or any(current.get(n)!=previous[n] for n in names):
        raise NaviError('OBJECT_NOT_FOUND','Visible object identity changed; refresh explorer')
    tables=[]
    total_columns=0
    for name in sorted(names):
        check_time()
        table=fresh.describe(name)
        check_time()
        _valid_pk(table)
        total_columns+=len(table.columns)
        if total_columns>MAX_GRAPH_COLUMNS:
            raise limit()
        tables.append(table)
    by_name={t.object.name:t for t in tables}
    relationships=[]
    omitted=0
    pair_count=0
    for table in tables:
        groups={}
        for cid,pos,a,target,b in table.foreign_keys:
            groups.setdefault(cid,[]).append((pos,a,target,b))
        for cid,group in sorted(groups.items()):
            ordered=sorted(group,key=lambda x:x[0])
            target=ordered[0][2]
            if ([v[0] for v in ordered]!=list(range(len(ordered)))
                    or any(v[2]!=target for v in ordered)
                    or len({v[1] for v in ordered})!=len(ordered)):
                raise unavailable()
            if target not in by_name:
                # Count visible references outside the selected graph only.
                # Never fetch or reveal names of those external objects here.
                omitted+=1
                continue
            target_columns={c.name for c in by_name[target].columns}
            pairs=tuple((a,b) for _,a,_,b in ordered)
            if any(b is not None and b not in target_columns for _,b in pairs):
                raise unavailable()
            # Preserve adapter-reported nulls for implicit target columns;
            # do not guess PK columns, uniqueness or row cardinalities.
            if any(b is None for _,b in pairs) and not all(b is None for _,b in pairs):
                raise unavailable()
            pair_count+=len(pairs)
            relationships.append(Relationship(table.object.name,target,cid,pairs))
            if len(relationships)>MAX_RELATIONSHIPS or pair_count>MAX_PAIRS:
                raise limit()
    check_time()
    # Last visibility check detects revocation/object-list drift while reading.
    final_dialect,final_objects=fresh.refresh()
    check_time()
    final={o.name:o for o in final_objects}
    if final_dialect!=dialect or any(final.get(n)!=current[n] for n in names):
        raise NaviError('OBJECT_NOT_FOUND','Visible object identity changed; refresh explorer')
    return Diagram(tuple(tables),tuple(relationships),omitted)


@dataclass(frozen=True)
class Node:
    name: str
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class Edge:
    index: int
    points: tuple[int,...]


def layout_diagram(graph):
    """Deterministic vertical node stack, one routing lane per FK constraint."""
    nodes=[]
    y=24
    for t in graph.tables:
        height=42+22*len(t.columns)
        nodes.append(Node(t.object.name,24,y,355,height))
        y+=height+36
    lookup={n.name:n for n in nodes}
    edges=[]
    for i,r in enumerate(graph.relationships):
        s,t=lookup[r.source],lookup[r.target]
        x=s.x+s.width
        lane=x+36+12*i
        sy=s.y+13
        ty=t.y+27
        edges.append(Edge(i,(x,sy,lane,sy,lane,ty,x,ty)))
    width=24+355+60+12*len(edges)
    return tuple(nodes),tuple(edges),(0,0,width,max(y,120))
