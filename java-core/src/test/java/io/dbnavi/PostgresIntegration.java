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
        var objects=result(s.call(request("schema.list",Map.of())));String listing=objects.toString();check(listing.contains("customers")&&listing.contains("orders")&&!listing.contains("hidden")&&!listing.contains("extra_visible"),"allowlist and permissions filter");
        var description=result(s.call(request("schema.describe",Map.of("name","customers"))));check(description.toString().contains("primary_key_position=1")&&description.toString().contains("Customer demo table"),"primary key and description metadata");
        var read=result(s.call(request("query.read",Map.of("sql","SELECT id, name FROM customers WHERE id >= ? ORDER BY id ASC","parameters",List.of(1),"max_rows",1))));check(read.get("row_count").equals(1)&&read.get("truncated").equals(true)&&read.toString().contains("Demo A"),"bound read with row truncation");
        var count=result(s.call(request("query.read",Map.of("sql","SELECT count(*) FROM customers"))));check(((List<?>)((List<?>)count.get("rows")).get(0)).get(0).toString().equals("2"),"count result");
        var large=result(s.call(request("query.read",Map.of("sql","SELECT amount FROM orders WHERE id = ?","parameters",List.of(3)))));check(large.toString().contains("type=int64")&&large.toString().contains("9007199254740993"),"large int64 lossless encoding");
        for(String denied:List.of("SELECT * FROM hidden","SELECT * FROM extra_visible","DELETE FROM customers","SELECT * FROM customers; DROP TABLE customers","SELECT pg_sleep(2) FROM customers"))check(code(s.call(request("query.read",Map.of("sql",denied)))).equals("SQL_DENIED"),"policy denies "+denied);
        check(code(s.call(request("schema.describe",Map.of("name","extra_visible")))).equals("OBJECT_NOT_FOUND"),"non-allowlisted metadata denied");
        try(Connection c=DriverManager.getConnection(System.getenv("DBNAVI_JDBC_URL"),System.getenv("DBNAVI_DB_USER"),System.getenv("DBNAVI_DB_PASSWORD"));Statement stmt=c.createStatement()){
            c.setAutoCommit(false);try{stmt.executeUpdate("UPDATE dbnavi_demo.customers SET name='test'");throw new AssertionError("reader is able to write");}catch(SQLException e){check("42501".equals(e.getSQLState())||"25006".equals(e.getSQLState()),"database role denies direct write");}finally{c.rollback();}
        }
        System.out.println("PostgreSQL integration assertions passed: "+passed);
    }
}
