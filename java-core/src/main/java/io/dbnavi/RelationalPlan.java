package io.dbnavi;

import java.nio.charset.StandardCharsets;
import java.util.*;
import static io.dbnavi.ReadService.*;

/** Validated structured read; only fixed SQL syntax and exact visible identifiers. */
final class RelationalPlan {
    static final String PROFILE="relational-read/0.1-draft";
    static final Set<String> OPS=Set.of("=","<>","<","<=",">",">=");
    static final Set<String> FUNCTIONS=Set.of("count","sum","avg","min","max");
    record Ref(String table,String column){}
    record Pair(String from,String to){}
    record Join(String table,long id,List<Pair> pairs){}
    record Agg(String function,Ref column){}
    record Filter(Ref column,String op,Object value){}
    record Compiled(String sql,List<Object> params,Set<Integer> decimalColumns){}
    final String table;
    final Join join;
    final List<Ref> columns;
    final List<Agg> aggregates;
    final List<Filter> filters;
    final int maxRows,timeoutMs;
    private RelationalPlan(String table,Join join,List<Ref> columns,List<Agg> aggregates,List<Filter> filters,int maxRows,int timeoutMs){
        this.table=table;this.join=join;this.columns=columns;this.aggregates=aggregates;this.filters=filters;this.maxRows=maxRows;this.timeoutMs=timeoutMs;
    }
    static Failure invalid(){return fail("INVALID_ARGUMENT","Invalid relational plan");}
    static Failure denied(){return fail("SQL_DENIED","Relational plan is outside the supported visible-object policy");}
    static Map<?,?> fields(Object value,String... keys){
        if(!(value instanceof Map<?,?> m)||!m.keySet().equals(Set.of(keys)))throw invalid();
        return m;
    }
    static String id(Object value){
        if(!(value instanceof String s)||!RestrictedSelect.validIdentifier(s))throw invalid();
        return s;
    }
    static List<?> seq(Object value,int max){
        if(!(value instanceof List<?> l)||l.size()>max)throw invalid();
        return l;
    }
    static long number(Object value,long min,long max){
        if(!(value instanceof Integer||value instanceof Long))throw invalid();
        long n=((Number)value).longValue();if(n<min||n>max)throw invalid();return n;
    }
    static Ref ref(Object value){var m=fields(value,"table","column");return new Ref(id(m.get("table")),id(m.get("column")));}
    static boolean scalar(Object v){
        return v instanceof Boolean||v instanceof Integer||v instanceof Long||
            (v instanceof Double d&&Double.isFinite(d))||
            (v instanceof String s&&s.indexOf(0)<0&&s.getBytes(StandardCharsets.UTF_8).length<=1024);
    }
    static RelationalPlan parse(Map<?,?> p){
        fields(p,"table","join","columns","aggregates","filters","max_rows","timeout_ms");
        String table=id(p.get("table"));
        Join join=null;
        if(p.get("join")!=null){
            var m=fields(p.get("join"),"table","constraint_id","pairs");
            String target=id(m.get("table"));if(table.equals(target))throw invalid();
            var pairs=new ArrayList<Pair>();
            for(Object v:seq(m.get("pairs"),16)){var pair=fields(v,"from_column","to_column");pairs.add(new Pair(id(pair.get("from_column")),id(pair.get("to_column"))));}
            if(pairs.isEmpty())throw invalid();
            join=new Join(target,number(m.get("constraint_id"),0,4294967295L),List.copyOf(pairs));
        }
        var columns=new ArrayList<Ref>();for(Object x:seq(p.get("columns"),16))columns.add(ref(x));
        if(new HashSet<>(columns).size()!=columns.size())throw invalid();
        var aggs=new ArrayList<Agg>();for(Object x:seq(p.get("aggregates"),8)){
            var m=fields(x,"function","column");if(!(m.get("function") instanceof String fn)||!FUNCTIONS.contains(fn))throw invalid();
            Ref col=m.get("column")==null?null:ref(m.get("column"));
            if(col==null&&!fn.equals("count"))throw invalid();
            aggs.add(new Agg(fn,col));
        }
        if(columns.isEmpty()&&aggs.isEmpty())throw invalid();
        var filters=new ArrayList<Filter>();for(Object x:seq(p.get("filters"),8)){
            var m=fields(x,"column","op","value");if(!(m.get("op") instanceof String op)||!OPS.contains(op)||!scalar(m.get("value")))throw invalid();
            filters.add(new Filter(ref(m.get("column")),op,m.get("value")));
        }
        return new RelationalPlan(table,join,List.copyOf(columns),List.copyOf(aggs),List.copyOf(filters),
            (int)number(p.get("max_rows"),1,MAX_ROWS),(int)number(p.get("timeout_ms"),1,MAX_TIMEOUT_MS));
    }
    List<String> tables(){return join==null?List.of(table):List.of(table,join.table());}
    private String family(Ref r,Map<String,Map<String,String>> visible,boolean integer){
        var cols=visible.get(r.table());String type=cols==null?null:cols.get(r.column());
        if(type==null||(integer&&!type.equals("integer")))throw denied();
        return type;
    }
    private String q(Ref r){return (r.table().equals(table)?"l":"r")+"."+RestrictedSelect.quote(r.column());}
    private String tableSql(String schema,String name,String alias){
        return "ONLY "+RestrictedSelect.quote(schema)+"."+RestrictedSelect.quote(name)+" AS "+alias;
    }
    Compiled compile(String schema,Map<String,Map<String,String>> visible,List<Map<String,Object>> edges){
        String from=tableSql(schema,table,"l");
        if(join!=null){
            var actual=edges.stream().filter(e->((Number)e.get("constraint_id")).longValue()==join.id()&&join.table().equals(e.get("to_table")))
                .sorted(Comparator.comparingInt(e->((Number)e.get("position")).intValue())).toList();
            if(actual.size()!=join.pairs().size())throw denied();
            var on=new ArrayList<String>();
            for(int i=0;i<actual.size();i++){
                var e=actual.get(i);var pair=join.pairs().get(i);
                if(((Number)e.get("position")).intValue()!=i||!pair.from().equals(e.get("from_column"))||!pair.to().equals(e.get("to_column")))throw denied();
                var a=new Ref(table,pair.from());var b=new Ref(join.table(),pair.to());
                if(!family(a,visible,false).equals(family(b,visible,false)))throw denied();
                on.add(q(a)+" = "+q(b));
            }
            from+=" INNER JOIN "+tableSql(schema,join.table(),"r")+" ON "+String.join(" AND ",on);
        }
        var projection=new ArrayList<String>();var groups=new ArrayList<String>();var orders=new ArrayList<String>();
        var decimal=new HashSet<Integer>();
        for(int i=0;i<columns.size();i++){
            var r=columns.get(i);family(r,visible,false);
            projection.add(q(r)+" AS c"+(i+1));groups.add(q(r));orders.add("c"+(i+1));
        }
        for(int i=0;i<aggregates.size();i++){
            var a=aggregates.get(i);String arg="*";
            if(a.column()!=null){family(a.column(),visible,!a.function().equals("count"));arg=q(a.column());}
            String expr="pg_catalog."+a.function()+"("+arg+")";
            if(a.function().equals("sum")||a.function().equals("avg")){
                expr="CAST("+expr+" AS pg_catalog.numeric)";
                decimal.add(columns.size()+i+1);
            }
            projection.add(expr+" AS a"+(i+1));
        }
        var predicates=new ArrayList<String>();var params=new ArrayList<Object>();
        for(var filter:filters){family(filter.column(),visible,false);predicates.add(q(filter.column())+" "+filter.op()+" ?");params.add(filter.value());}
        String sql="SELECT "+String.join(", ",projection)+" FROM "+from;
        if(!predicates.isEmpty())sql+=" WHERE "+String.join(" AND ",predicates);
        if(!aggregates.isEmpty()&&!groups.isEmpty())sql+=" GROUP BY "+String.join(", ",groups);
        if(!orders.isEmpty())sql+=" ORDER BY "+String.join(", ",orders);
        return new Compiled(sql+" LIMIT ?",List.copyOf(params),Set.copyOf(decimal));
    }
}
