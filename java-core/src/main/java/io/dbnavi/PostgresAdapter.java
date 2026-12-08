package io.dbnavi;

import java.sql.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import static io.dbnavi.ReadService.*;

/** Experimental PostgreSQL adapter: trusted operator configuration, least-privilege role, restricted reads. */
public final class PostgresAdapter implements ReadService.Adapter {
    @FunctionalInterface public interface Connections { Connection open() throws SQLException; }
    private final Connections connections;
    private final String schema;
    private final Set<String> allowed;
    private final boolean canonicalValues;
    private final boolean relationalRead;
    private static final Set<String> TYPES=Set.of("int2","int4","int8","bool","text","varchar","bpchar","float4","float8","bytea");
    private record Column(String name,String type,String nativeType,boolean nullable,String description,boolean safe,boolean canonical,int pk){}
    public PostgresAdapter(Connections connections,String schema,Set<String> allowed){
        this(connections,schema,allowed,false);
    }
    public PostgresAdapter(Connections connections,String schema,Set<String> allowed,boolean canonicalValues){
        this(connections,schema,allowed,canonicalValues,false);
    }
    public PostgresAdapter(Connections connections,String schema,Set<String> allowed,boolean canonicalValues,boolean relationalRead){
        this.canonicalValues=canonicalValues;
        this.relationalRead=relationalRead;
        this.connections=Objects.requireNonNull(connections);
        require(RestrictedSelect.validIdentifier(schema)&&!schema.startsWith("pg_")&&!schema.equals("information_schema"),"Invalid operator schema");
        require(allowed!=null&&!allowed.isEmpty()&&allowed.stream().allMatch(RestrictedSelect::validIdentifier),"Explicit lowercase table allowlist required");
        this.schema=schema;this.allowed=Set.copyOf(allowed);
    }
    public static PostgresAdapter fromEnvironment(){
        String url=System.getenv("DBNAVI_JDBC_URL"),user=System.getenv("DBNAVI_DB_USER"),password=System.getenv("DBNAVI_DB_PASSWORD"),schema=System.getenv("DBNAVI_DB_SCHEMA"),tables=System.getenv("DBNAVI_ALLOWED_TABLES");
        require(url!=null&&url.startsWith("jdbc:postgresql:")&&user!=null&&!user.isBlank()&&password!=null&&tables!=null,"Missing operator database configuration");
        require(url.matches("jdbc:postgresql://(?:localhost|127\\.0\\.0\\.1):[0-9]{1,5}/[a-zA-Z0-9_]+"),"This demo accepts only a loopback PostgreSQL JDBC URL");
        Properties p=new Properties();p.setProperty("user",user);p.setProperty("password",password);p.setProperty("connectTimeout","5");p.setProperty("socketTimeout","6");p.setProperty("readOnlyMode","transaction");p.setProperty("preferQueryMode","extended");
        String typed=System.getenv().getOrDefault("DBNAVI_CANONICAL_VALUES","0");
        require(typed.equals("0")||typed.equals("1"),"Invalid operator value profile setting");
        String relational=System.getenv().getOrDefault("DBNAVI_RELATIONAL_READ","0");
        require(relational.equals("0")||relational.equals("1"),"Invalid operator relational profile setting");
        // Use PostgreSQL textual representations for exact canonical value conversion.
        if(typed.equals("1"))p.setProperty("binaryTransfer","false");
        // Local disposable demo only. For remote deployment require TLS verification and review credentials/network policy.
        return new PostgresAdapter(()->DriverManager.getConnection(url,p),schema==null?"dbnavi_demo":schema,new HashSet<>(Arrays.stream(tables.split(",",-1)).map(String::strip).toList()),typed.equals("1"),relational.equals("1"));
    }
    private Connection open(int timeout) throws SQLException {
        Connection c=connections.open();
        try {
            c.setReadOnly(true);c.setAutoCommit(false);
            try(Statement s=c.createStatement()){
                s.execute("SET TRANSACTION READ ONLY");
                s.execute("SET LOCAL search_path = pg_catalog");
                if(canonicalValues){
                    s.execute("SET LOCAL DateStyle = 'ISO, YMD'");
                    s.execute("SET LOCAL TIME ZONE 'UTC'");
                }
                s.execute("SET LOCAL statement_timeout = "+timeout);
                s.execute("SET LOCAL lock_timeout = "+timeout);
            }
            try(Statement s=c.createStatement();ResultSet r=s.executeQuery("SHOW transaction_read_only")){
                if(!r.next()||!"on".equals(r.getString(1)))throw fail("SQL_DENIED","Database did not confirm read-only transaction");
            }
            return c;
        }catch(SQLException|RuntimeException e){try{c.close();}catch(SQLException ignored){}throw e;}
    }
    public Map<String,Object> capabilities(){var result=obj("source_id","local","dialect","postgresql","operations",List.of("capabilities.get","schema.list","schema.describe","query.read"),"read_only",true,"write_supported",false,"limits",obj("max_rows",MAX_ROWS,"max_timeout_ms",MAX_TIMEOUT_MS,"max_result_bytes",MAX_RESULT_BYTES,"max_sql_bytes",MAX_SQL_BYTES),"features",obj("parameter_binding",true,"relationships",true,"transactions_write",false,"column_policy",false,"semantic_metadata",false,"restricted_select",true,"canonical_values",canonicalValues));
        var profiles=new ArrayList<String>();if(canonicalValues)profiles.add(CanonicalValues.PROFILE);
        if(relationalRead){
            profiles.add(RelationalPlan.PROFILE);profiles.add("query-explain/0.1-draft");
            result.put("operations",List.of("capabilities.get","schema.list","schema.describe","query.read","query.relational","query.explain"));
            @SuppressWarnings("unchecked") var features=(Map<String,Object>)result.get("features");
            features.put("relational_read",true);features.put("query_explain",true);
        }
        if(!profiles.isEmpty())result.put("profiles",profiles);
        return result;}
    private Map<String,Object> object(Connection c,String name)throws SQLException{return obj("catalog",c.getCatalog(),"schema",schema,"name",name,"kind","table");}
    private static final String TABLES="SELECT c.relname FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=? AND c.relkind='r' AND NOT c.relispartition AND pg_catalog.has_schema_privilege(n.oid,'USAGE') AND pg_catalog.has_table_privilege(c.oid,'SELECT') ORDER BY c.relname";
    private List<String> names(Connection c)throws SQLException{
        List<String> result=new ArrayList<>();
        try(PreparedStatement s=c.prepareStatement(TABLES)){s.setString(1,schema);try(ResultSet r=s.executeQuery()){while(r.next()){String name=r.getString(1);if(allowed.contains(name))result.add(name);}}}
        return result;
    }
    public Map<String,Object> listObjects()throws SQLException{
        try(Connection c=open(1500)){var objects=new ArrayList<Map<String,Object>>();for(String n:names(c))objects.add(object(c,n));return obj("source_id","local","objects",objects);}
    }
    private static final String COLS="""
        SELECT a.attname,t.typname,pg_catalog.format_type(a.atttypid,a.atttypmod),a.attnotnull,
               pg_catalog.col_description(c.oid,a.attnum),tn.nspname,
               COALESCE((SELECT k.pos FROM pg_catalog.pg_index i
                 CROSS JOIN LATERAL pg_catalog.unnest(i.indkey::smallint[]) WITH ORDINALITY AS k(attnum,pos)
                 WHERE i.indrelid=c.oid AND i.indisprimary AND k.attnum=a.attnum AND k.pos<=i.indnkeyatts),0)
          FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
          JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid
          JOIN pg_catalog.pg_type t ON t.oid=a.atttypid JOIN pg_catalog.pg_namespace tn ON tn.oid=t.typnamespace
         WHERE n.nspname=? AND c.relname=? AND c.relkind='r' AND NOT c.relispartition
           AND a.attnum>0 AND NOT a.attisdropped
         ORDER BY a.attnum
        """;
    private List<Column> columns(Connection c,String name)throws SQLException{
        if(!allowed.contains(name)||!names(c).contains(name))throw fail("OBJECT_NOT_FOUND","Object not found or not allowed");
        // Lock trusted ordinary table against concurrent DROP/ALTER/rename until transaction ends.
        // LOCK in ACCESS SHARE is permitted in a PostgreSQL read-only transaction.
        try(Statement s=c.createStatement()){s.execute("LOCK TABLE ONLY "+RestrictedSelect.quote(schema)+"."+RestrictedSelect.quote(name)+" IN ACCESS SHARE MODE");}
        // Recheck relation kind and privilege after acquiring lock.
        if(!names(c).contains(name))throw fail("OBJECT_NOT_FOUND","Object not found or not allowed");
        List<Column> cols=new ArrayList<>();
        try(PreparedStatement s=c.prepareStatement(COLS)){s.setString(1,schema);s.setString(2,name);try(ResultSet r=s.executeQuery()){while(r.next()){
            String type=r.getString(2);cols.add(new Column(r.getString(1),type,r.getString(3),!r.getBoolean(4),r.getString(5),"pg_catalog".equals(r.getString(6))&&TYPES.contains(type),"pg_catalog".equals(r.getString(6))&&CanonicalValues.TYPES.contains(type),r.getInt(7)));
        }}}
        return cols;
    }
    // The same-schema ordinary-table profile does not expose external or
    // non-visible targets. Match paired conkey/confkey entries by ordinal,
    // not by the physical attribute order or by a possibly repeated FK name.
    private static final String FOREIGN_KEYS="""
        SELECT fk.oid::bigint, idx.pos - 1, src_col.attname, dst.relname, dst_col.attname
          FROM pg_catalog.pg_constraint fk
          JOIN pg_catalog.pg_class src ON src.oid=fk.conrelid
          JOIN pg_catalog.pg_namespace sn ON sn.oid=src.relnamespace
          JOIN pg_catalog.pg_class dst ON dst.oid=fk.confrelid
          JOIN pg_catalog.pg_namespace dn ON dn.oid=dst.relnamespace
          CROSS JOIN LATERAL pg_catalog.generate_subscripts(fk.conkey,1) AS idx(pos)
          JOIN pg_catalog.pg_attribute src_col
            ON src_col.attrelid=src.oid AND src_col.attnum=fk.conkey[idx.pos]
          JOIN pg_catalog.pg_attribute dst_col
            ON dst_col.attrelid=dst.oid AND dst_col.attnum=fk.confkey[idx.pos]
         WHERE fk.contype='f' AND sn.nspname=? AND src.relname=?
           AND src.relkind='r' AND NOT src.relispartition
           AND dn.oid=sn.oid AND dst.relkind='r' AND NOT dst.relispartition
           AND NOT src_col.attisdropped AND NOT dst_col.attisdropped
           AND pg_catalog.has_schema_privilege(sn.oid,'USAGE')
           AND pg_catalog.has_table_privilege(src.oid,'SELECT')
           AND pg_catalog.has_table_privilege(dst.oid,'SELECT')
         ORDER BY fk.oid,idx.pos
        """;
    private List<Map<String,Object>> foreignKeys(Connection c,String name)throws SQLException{
        var edges=new ArrayList<Map<String,Object>>();
        long bytes=2;
        try(PreparedStatement s=c.prepareStatement(FOREIGN_KEYS)){
            s.setString(1,schema);s.setString(2,name);
            try(ResultSet r=s.executeQuery()){
                while(r.next()){
                    String target=r.getString(4);
                    if(!allowed.contains(target))continue;
                    // A PostgreSQL OID is unsigned 32-bit; preserve it as a long.
                    // It identifies a constraint in this catalog, not its permanent incarnation.
                    var edge=obj("constraint_id",r.getLong(1),"position",r.getInt(2),
                                 "from_column",r.getString(3),"to_table",target,"to_column",r.getString(5));
                    bytes+=JsonSize.upper(edge)+1;
                    if(bytes>MAX_RESULT_BYTES)throw fail("RESULT_LIMIT","Foreign key metadata exceeds size limit");
                    edges.add(edge);
                }
            }
        }
        return edges;
    }
    public Map<String,Object> describe(String name)throws SQLException{
        try(Connection c=open(1500)){
            var result=new ArrayList<Map<String,Object>>();for(Column x:columns(c,name))result.add(obj("name",x.name(),"native_type",x.nativeType(),"nullable",x.nullable(),"primary_key_position",x.pk(),"description",x.description()));
            String description=null;
            try(PreparedStatement s=c.prepareStatement("SELECT pg_catalog.obj_description(c.oid,'pg_class') FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=? AND c.relname=?")){s.setString(1,schema);s.setString(2,name);try(ResultSet r=s.executeQuery()){if(r.next())description=r.getString(1);}}
            var metadata=obj("source_id","local","object",object(c,name),"columns",result,"foreign_keys",foreignKeys(c,name),"description",description);
            if(JsonSize.upper(metadata)>MAX_RESULT_BYTES)throw fail("RESULT_LIMIT","Object metadata exceeds size limit");
            return metadata;
        }
    }
    public Map<String,Object> relational(Map<?,?> raw)throws SQLException{
        return runRelational(raw,false);
    }
    public Map<String,Object> explain(Map<?,?> raw)throws SQLException{
        return runRelational(raw,true);
    }
    private Map<String,Object> runRelational(Map<?,?> raw,boolean explain)throws SQLException{
        if(!relationalRead)throw fail("METHOD_UNSUPPORTED","Relational read is not enabled");
        RelationalPlan plan=RelationalPlan.parse(raw);
        long start=System.nanoTime(),end=start+TimeUnit.MILLISECONDS.toNanos(plan.timeoutMs);
        try(Connection c=open(plan.timeoutMs)){
            // Lock both ordinary tables in deterministic order before inspecting
            // the declared FK and compiling. Existing DB grants are authoritative.
            var names=new ArrayList<>(plan.tables());Collections.sort(names);
            var visible=new HashMap<String,Map<String,String>>();
            for(String name:names){
                deadline(end);
                var cols=new HashMap<String,String>();
                for(Column col:columns(c,name)){
                    if(!col.safe())continue; // excludes custom/native unsupported types
                    if(Set.of("int2","int4","int8").contains(col.type()))cols.put(col.name(),"integer");
                    else if(Set.of("text","varchar","bpchar").contains(col.type()))cols.put(col.name(),"text");
                }
                visible.put(name,cols);
            }
            var edges=plan.join==null?List.<Map<String,Object>>of():foreignKeys(c,plan.table);
            var compiled=plan.compile(schema,visible,edges);
            deadline(end);
            long remaining=Math.max(1,TimeUnit.NANOSECONDS.toMillis(end-System.nanoTime()));
            try(Statement s=c.createStatement()){s.execute("SET LOCAL statement_timeout = "+remaining);}
            // Never accept EXPLAIN options or SQL from a caller. ANALYZE is always false.
            String sql=explain?"EXPLAIN (ANALYZE FALSE, COSTS TRUE, FORMAT TEXT) "+compiled.sql():compiled.sql();
            int outputRows=explain?200:plan.maxRows;
            try(PreparedStatement s=c.prepareStatement(sql)){
                s.setQueryTimeout((int)Math.max(1,(remaining+999)/1000));s.setFetchSize(Math.min(100,outputRows+1));
                for(int i=0;i<compiled.params().size();i++)s.setObject(i+1,compiled.params().get(i));
                s.setInt(compiled.params().size()+1,plan.maxRows+1);
                try(ResultSet r=s.executeQuery()){
                    var metadata=r.getMetaData();var outputCols=new ArrayList<Map<String,Object>>();var rows=new ArrayList<List<Object>>();
                    for(int j=1;j<=metadata.getColumnCount();j++)outputCols.add(obj("name",metadata.getColumnLabel(j)));
                    long size=JsonSize.upper(outputCols)+2;boolean truncated=false;
                    while(r.next()){
                        deadline(end);if(rows.size()>=outputRows){truncated=true;break;}
                        var row=new ArrayList<Object>();
                        for(int j=1;j<=metadata.getColumnCount();j++){
                            if(!explain&&compiled.decimalColumns().contains(j)){
                                var n=r.getBigDecimal(j);
                                row.add(n==null?null:CanonicalValues.encodeNativeText("numeric",n.toPlainString()));
                            }else row.add(encode(r.getObject(j)));
                        }
                        long n=JsonSize.upper(row)+2;if(size+n>MAX_RESULT_BYTES){truncated=true;break;}rows.add(row);size+=n;
                    }
                    deadline(end);
                    var result=obj("source_id","local","dialect","postgresql","columns",outputCols,"rows",rows,"row_count",rows.size(),"truncated",truncated,"elapsed_ms",TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-start));
                    if(explain){
                        result.put("profile","query-explain/0.1-draft");
                        result.put("plan_format","postgresql_explain_text");
                        result.put("analyze",false);result.put("execution_performed",false);
                    }
                    return result;
                }
            }
        }catch(SQLException e){
            String state=e.getSQLState();
            if("57014".equals(state)||"55P03".equals(state)||System.nanoTime()>=end)throw fail("QUERY_TIMEOUT","Query exceeded time budget");
            if("42501".equals(state)||"25006".equals(state))throw fail("SQL_DENIED","Database permission or read-only policy denied operation");
            if(state!=null&&state.startsWith("08"))throw fail("SOURCE_UNAVAILABLE","Configured source could not be accessed");
            throw fail("QUERY_FAILED","Relational read failed; check supported types and values");
        }
    }
    private static Object encode(Object v){
        if(v==null||v instanceof String||v instanceof Boolean||v instanceof Integer||v instanceof Short)return v;
        if(v instanceof Long l)return l>9007199254740991L||l< -9007199254740991L?obj("type","int64","value",l.toString()):l;
        if(v instanceof Double||v instanceof Float){double d=((Number)v).doubleValue();if(Double.isNaN(d))throw fail("QUERY_FAILED","Unsupported non-finite value");return Double.isFinite(d)?d:obj("type","float64","value",d>0?"inf":"-inf");}
        if(v instanceof byte[] b)return obj("type","binary","encoding","base64","value",Base64.getEncoder().encodeToString(b));
        throw fail("QUERY_FAILED","Database value type is not supported by this profile");
    }
    private static void deadline(long deadline){if(System.nanoTime()>=deadline)throw fail("QUERY_TIMEOUT","Query exceeded time budget");}
    public Map<String,Object> query(String sql,List<?> parameters,int maxRows,int timeoutMs)throws SQLException{
        require(maxRows>=1&&maxRows<=MAX_ROWS&&timeoutMs>=1&&timeoutMs<=MAX_TIMEOUT_MS,"Invalid read bounds");
        RestrictedSelect.Plan plan=RestrictedSelect.parse(sql,allowed,parameters.size());
        long start=System.nanoTime(),end=start+TimeUnit.MILLISECONDS.toNanos(timeoutMs);
        try(Connection c=open(timeoutMs)){
            var cols=columns(c,plan.table());var byName=new LinkedHashMap<String,Column>();for(var x:cols)byName.put(x.name(),x);
            var selected=new ArrayList<String>();if(!plan.count()){selected.addAll(plan.projection().isEmpty()?byName.keySet():plan.projection());}
            // New built-in value types are projection-only. Existing predicates
            // and ordering retain their old type allowlist and parameter rules.
            for(String n:selected){
                Column col=byName.get(n);
                if(col==null||!(col.safe()||(canonicalValues&&col.canonical())))throw RestrictedSelect.denied();
            }
            for(var f:plan.filters())if(!byName.containsKey(f.column())||!byName.get(f.column()).safe())throw RestrictedSelect.denied();
            if(plan.order()!=null&&(!byName.containsKey(plan.order())||!byName.get(plan.order()).safe()))throw RestrictedSelect.denied();
            String compiled=plan.compile(schema,byName.keySet());
            deadline(end);
            long remaining=Math.max(1,TimeUnit.NANOSECONDS.toMillis(end-System.nanoTime()));
            try(Statement s=c.createStatement()){s.execute("SET LOCAL statement_timeout = "+remaining);}
            try(PreparedStatement s=c.prepareStatement(compiled)){
                s.setQueryTimeout((int)Math.max(1,(remaining+999)/1000));s.setFetchSize(Math.min(100,maxRows+1));
                // Explicit parameter types; no arbitrary JDBC object or type name supplied by agent.
                for(int i=0;i<parameters.size();i++)s.setObject(i+1,parameters.get(i));s.setInt(parameters.size()+1,maxRows+1);
                try(ResultSet r=s.executeQuery()){
                    var metadata=r.getMetaData();var outputCols=new ArrayList<Map<String,Object>>();var rows=new ArrayList<List<Object>>();
                    for(int j=1;j<=metadata.getColumnCount();j++)outputCols.add(obj("name",metadata.getColumnLabel(j)));
                    long size=JsonSize.upper(outputCols)+2;if(size>MAX_RESULT_BYTES)throw fail("RESULT_LIMIT","Result metadata exceeds size limit");boolean truncated=false;
                    while(r.next()){
                        deadline(end);if(rows.size()>=maxRows){truncated=true;break;}
                        var row=new ArrayList<Object>();
                        for(int j=1;j<=metadata.getColumnCount();j++){
                            Column col=plan.count()?null:byName.get(selected.get(j-1));
                            if(col!=null&&col.canonical()&&canonicalValues)row.add(CanonicalValues.encodeNativeText(col.type(),r.getString(j)));
                            else row.add(encode(r.getObject(j)));
                        }
                        long n=JsonSize.upper(row)+2;if(size+n>MAX_RESULT_BYTES){truncated=true;break;}rows.add(row);size+=n;
                    }
                    deadline(end);return obj("source_id","local","dialect","postgresql","columns",outputCols,"rows",rows,"row_count",rows.size(),"truncated",truncated,"elapsed_ms",TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-start));
                }
            }
        }catch(SQLException e){
            String state=e.getSQLState();if("57014".equals(state)||"55P03".equals(state)||System.nanoTime()>=end)throw fail("QUERY_TIMEOUT","Query exceeded time budget");
            if("42501".equals(state)||"25006".equals(state))throw fail("SQL_DENIED","Database permission or read-only policy denied operation");
            if(state!=null&&state.startsWith("08"))throw fail("SOURCE_UNAVAILABLE","Configured source could not be accessed");
            throw fail("QUERY_FAILED","Read query failed; check SQL and parameter types");
        }
    }
}
