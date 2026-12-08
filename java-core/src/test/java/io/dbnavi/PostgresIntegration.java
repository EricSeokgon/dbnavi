package io.dbnavi;
import java.sql.*;
import java.util.*;
import static io.dbnavi.ReadService.*;
import static io.dbnavi.CoreTest.*;

/** Run only with freshly provisioned disposable DB via java-core/sql/demo.sql. */
public final class PostgresIntegration {
    private static int passed;
    static void check(boolean b,String name){if(!b)throw new AssertionError(name);passed++;System.out.println("PASS "+name);}
    static Map<?,?> result(Map<String,Object> r){if(!ok(r))throw new AssertionError(r.toString());return (Map<?,?>)r.get("result");}
    public static void main(String[] args)throws Exception{
        var s=new ReadService(PostgresAdapter.fromEnvironment());
        var cap=result(s.call(request("capabilities.get",Map.of())));check(cap.get("dialect").equals("postgresql")&&cap.get("read_only").equals(true),"PostgreSQL capabilities");
        check(Boolean.TRUE.equals(((Map<?,?>)cap.get("features")).get("relationships")),"PostgreSQL relationship capability");
        var objects=result(s.call(request("schema.list",Map.of())));String listing=objects.toString();check(listing.contains("customers")&&listing.contains("orders")&&!listing.contains("hidden")&&!listing.contains("extra_visible"),"allowlist and permissions filter");
        var description=result(s.call(request("schema.describe",Map.of("name","customers"))));check(description.toString().contains("primary_key_position=1")&&description.toString().contains("Customer demo table"),"primary key and description metadata");
        var orderMetadata=result(s.call(request("schema.describe",Map.of("name","orders"))));
        var orderEdges=(List<?>)orderMetadata.get("foreign_keys");
        check(orderEdges.size()==1,"orders declared FK count");
        var orderEdge=(Map<?,?>)orderEdges.get(0);
        check(orderEdge.get("from_column").equals("customer_id")&&orderEdge.get("to_table").equals("customers")&&orderEdge.get("to_column").equals("id")&&orderEdge.get("position").equals(0),"orders FK mapping");
        check(((List<?>)description.get("foreign_keys")).isEmpty(),"no declared outgoing FK on customers");
        var fkService=new ReadService(new PostgresAdapter(
            ()->DriverManager.getConnection(System.getenv("DBNAVI_JDBC_URL"),System.getenv("DBNAVI_DB_USER"),System.getenv("DBNAVI_DB_PASSWORD")),
            "dbnavi_demo",Set.of("fk_child","fk_parent","fk_denied_parent","customers")));
        var child=result(fkService.call(request("schema.describe",Map.of("name","fk_child"))));
        var edges=(List<?>)child.get("foreign_keys");
        check(edges.size()==3,"only complete visible composite and customer FK edges");
        var pair=new ArrayList<Map<?,?>>();
        for(Object raw:edges){
            var edge=(Map<?,?>)raw;
            if(edge.get("to_table").equals("fk_parent"))pair.add(edge);
            else check(edge.get("to_table").equals("customers"),"no hidden or out-of-scope FK target");
        }
        check(pair.size()==2&&Objects.equals(pair.get(0).get("constraint_id"),pair.get(1).get("constraint_id")),"composite constraint grouping");
        check(pair.get(0).get("position").equals(0)&&pair.get(0).get("from_column").equals("x")&&pair.get(0).get("to_column").equals("b"),"composite first key position");
        check(pair.get(1).get("position").equals(1)&&pair.get(1).get("from_column").equals("y")&&pair.get(1).get("to_column").equals("a"),"composite second key position");
        check(code(fkService.call(request("schema.describe",Map.of("name","fk_denied_parent")))).equals("OBJECT_NOT_FOUND"),"allowlisted but unprivileged FK target denied");
        check(code(fkService.call(request("schema.describe",Map.of("name","fk_extra_parent")))).equals("OBJECT_NOT_FOUND"),"privileged but non-allowlisted FK target denied");
        var noTarget=new ReadService(new PostgresAdapter(
            ()->DriverManager.getConnection(System.getenv("DBNAVI_JDBC_URL"),System.getenv("DBNAVI_DB_USER"),System.getenv("DBNAVI_DB_PASSWORD")),
            "dbnavi_demo",Set.of("fk_child")));
        check(((List<?>)result(noTarget.call(request("schema.describe",Map.of("name","fk_child")))).get("foreign_keys")).isEmpty(),"all invisible FK targets suppressed");
        var read=result(s.call(request("query.read",Map.of("sql","SELECT id, name FROM customers WHERE id >= ? ORDER BY id ASC","parameters",List.of(1),"max_rows",1))));check(read.get("row_count").equals(1)&&read.get("truncated").equals(true)&&read.toString().contains("Demo A"),"bound read with row truncation");
        var count=result(s.call(request("query.read",Map.of("sql","SELECT count(*) FROM customers"))));check(((List<?>)((List<?>)count.get("rows")).get(0)).get(0).toString().equals("2"),"count result");
        var large=result(s.call(request("query.read",Map.of("sql","SELECT amount FROM orders WHERE id = ?","parameters",List.of(3)))));check(large.toString().contains("type=int64")&&large.toString().contains("9007199254740993"),"large int64 lossless encoding");
        for(String denied:List.of("SELECT * FROM hidden","SELECT * FROM extra_visible","DELETE FROM customers","SELECT * FROM customers; DROP TABLE customers","SELECT pg_sleep(2) FROM customers"))check(code(s.call(request("query.read",Map.of("sql",denied)))).equals("SQL_DENIED"),"policy denies "+denied);
        check(code(s.call(request("schema.describe",Map.of("name","extra_visible")))).equals("OBJECT_NOT_FOUND"),"non-allowlisted metadata denied");
        try(Connection c=DriverManager.getConnection(System.getenv("DBNAVI_JDBC_URL"),System.getenv("DBNAVI_DB_USER"),System.getenv("DBNAVI_DB_PASSWORD"));Statement stmt=c.createStatement()){
            c.setAutoCommit(false);try{stmt.executeUpdate("UPDATE dbnavi_demo.customers SET name='test'");throw new AssertionError("reader is able to write");}catch(SQLException e){check("42501".equals(e.getSQLState())||"25006".equals(e.getSQLState()),"database role denies direct write");}finally{c.rollback();}
        }
        var typed=new ReadService(new PostgresAdapter(
            ()->{var p=new Properties();p.setProperty("user",System.getenv("DBNAVI_DB_USER"));p.setProperty("password",System.getenv("DBNAVI_DB_PASSWORD"));p.setProperty("binaryTransfer","false");return DriverManager.getConnection(System.getenv("DBNAVI_JDBC_URL"),p);},
            "dbnavi_demo",Set.of("canonical_demo"),true));
        var plain=new ReadService(new PostgresAdapter(
            ()->DriverManager.getConnection(System.getenv("DBNAVI_JDBC_URL"),System.getenv("DBNAVI_DB_USER"),System.getenv("DBNAVI_DB_PASSWORD")),
            "dbnavi_demo",Set.of("canonical_demo")));
        String typedSql="SELECT amount, day, clock, local_ts, instant, raw_json, normalized_json FROM canonical_demo WHERE id = ?";
        Map<String,Object> args1=Map.of("sql",typedSql,"parameters",List.of(1));
        check(code(plain.call(request("query.read",args1))).equals("SQL_DENIED"),"canonical types remain disabled by default");
        var valueCap=result(typed.call(request("capabilities.get",Map.of())));
        check(((List<?>)valueCap.get("profiles")).contains(CanonicalValues.PROFILE),"canonical value capability");
        var typedRows=(List<?>)result(typed.call(request("query.read",args1))).get("rows");
        var cells=(List<?>)typedRows.get(0);
        check(cells.get(0).equals(obj("type","decimal","value","12345678901234567890.1234567890","scale",10)),"numeric precision and scale");
        check(cells.get(1).equals(obj("type","date","value","2024-02-29")),"canonical date");
        check(cells.get(2).equals(obj("type","time","value","23:59:59.123456")),"microsecond time");
        check(cells.get(3).equals(obj("type","timestamp","value","2026-12-08T12:34:56.123456")),"local timestamp precision");
        check(cells.get(4).equals(obj("type","timestamp_with_timezone","value","2026-12-08T03:34:56.123456Z")),"UTC instant normalization");
        check(cells.get(5).equals(obj("type","json","format","json","value","{\"a\":900719925474099312345,\"a\":null}")),"opaque JSON number and duplicate keys");
        check(cells.get(6).equals(obj("type","json","format","jsonb","value","null")),"JSON null preserved");
        var nullRows=(List<?>)result(typed.call(request("query.read",Map.of("sql",typedSql,"parameters",List.of(2))))).get("rows");
        check(((List<?>)nullRows.get(0)).stream().allMatch(Objects::isNull),"SQL NULL preserved");
        for(String column:List.of("amount","day","clock","local_ts","instant"))
            check(code(typed.call(request("query.read",Map.of("sql","SELECT "+column+" FROM canonical_demo WHERE id = ?","parameters",List.of(3))))).equals("QUERY_FAILED"),"unsupported native value rejected: "+column);
        for(String sql:List.of("SELECT unsupported FROM canonical_demo","SELECT amount FROM canonical_demo ORDER BY amount","SELECT amount FROM canonical_demo WHERE amount = ?","DELETE FROM canonical_demo")){
            Map<String,Object> p=sql.endsWith("?")?Map.of("sql",sql,"parameters",List.of("1.00")):Map.of("sql",sql);
            check(code(typed.call(request("query.read",p))).equals("SQL_DENIED"),"value profile preserves SQL policy: "+sql);
        }
        System.out.println("PostgreSQL integration assertions passed: "+passed);
    }
}
