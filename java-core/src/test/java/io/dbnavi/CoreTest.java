package io.dbnavi;
import java.sql.SQLException;
import java.util.*;
import static io.dbnavi.ReadService.*;

/** No external dependencies; run with Java 21. Tests contracts and SQL policy, not PostgreSQL I/O. */
public final class CoreTest {
    private static int passed;
    private static void check(boolean b,String name){if(!b)throw new AssertionError(name);passed++;System.out.println("PASS "+name);}
    private static void rejects(String sql,int count,String code){try{RestrictedSelect.parse(sql,Set.of("customers"),count);throw new AssertionError("Unexpected acceptance: "+sql);}catch(Failure f){check(f.code.equals(code),"rejects "+sql);}}
    static Map<String,Object> request(String method,Map<String,Object> p){return obj("version",VERSION,"request_id","test-01","method",method,"params",p);}
    static boolean ok(Map<String,Object> result){return Boolean.TRUE.equals(result.get("ok"));}
    static String code(Map<String,Object> result){return String.valueOf(((Map<?,?>)result.get("error")).get("code"));}
    public static void main(String[] args){
        var allowed=Set.of("customers");var cols=new LinkedHashSet<>(List.of("id","name","amount"));
        var p=RestrictedSelect.parse("SELECT id, name FROM customers WHERE id >= ? AND amount < ? ORDER BY name DESC",allowed,2);
        check(p.compile("dbnavi_demo",cols).equals("SELECT \"id\", \"name\" FROM ONLY \"dbnavi_demo\".\"customers\" WHERE \"id\" >= ? AND \"amount\" < ? ORDER BY \"name\" DESC LIMIT ?"),"compiled bounded SELECT");
        check(RestrictedSelect.parse("SELECT * FROM customers",allowed,0).compile("dbnavi_demo",cols).startsWith("SELECT \"id\", \"name\", \"amount\""),"wildcard preserves column order");
        check(RestrictedSelect.parse("select count(*) from customers where id = ?",allowed,1).compile("dbnavi_demo",cols).startsWith("SELECT pg_catalog.count(*) AS count"),"qualified count");
        for(String bad:List.of("UPDATE customers SET name = ?","DELETE FROM customers","INSERT INTO customers VALUES (?)","DROP TABLE customers","SELECT * FROM hidden","SELECT * FROM customers; DELETE FROM customers","SELECT pg_sleep(2) FROM customers","SELECT * FROM customers FOR UPDATE","SELECT * FROM customers -- comment","SELECT * FROM customers WHERE id = 2","SELECT * FROM customers WHERE id = ? OR id = ?","SELECT * FROM customers UNION SELECT * FROM hidden","SELECT * FROM customers JOIN hidden ON customers.id=hidden.id","WITH a AS (DELETE FROM customers RETURNING *) SELECT * FROM a","SELECT * FROM pg_catalog.pg_user","SELECT * FROM customers /*x*/","SELECT * FROM customers WHERE name = ?;","SELECT * FROM customers LIMIT 2","SELECT * INTO other FROM customers"))rejects(bad,0,"SQL_DENIED");
        rejects("SELECT id FROM customers WHERE id = ?",0,"INVALID_ARGUMENT");
        try{RestrictedSelect.parse("SELECT secret FROM customers",allowed,0).compile("dbnavi_demo",cols);throw new AssertionError("unknown column");}catch(Failure f){check(f.code.equals("SQL_DENIED"),"unknown column denied");}
        ReadService service=new ReadService(new Adapter(){
            public Map<String,Object> capabilities(){return obj("read_only",true);}
            public Map<String,Object> listObjects(){return obj("objects",List.of());}
            public Map<String,Object> describe(String n){throw fail("OBJECT_NOT_FOUND","Object not found or not allowed");}
            public Map<String,Object> query(String sql,List<?> parameters,int maxRows,int timeoutMs)throws SQLException{
                if(sql.equals("connection error"))throw new SQLException("do not disclose credentials");
                return obj("rows",List.of(),"row_count",0,"max_rows",maxRows,"timeout_ms",timeoutMs);
            }
        });
        check(ok(service.call(request("capabilities.get",Map.of()))),"capabilities envelope");
        check(ok(service.call(request("schema.list",Map.of()))),"list envelope");
        check(code(service.call(request("schema.describe",Map.of("name","missing")))).equals("OBJECT_NOT_FOUND"),"adapter failure mapping");
        var valid=service.call(request("query.read",Map.of("sql","SELECT * FROM customers")));
        check(ok(valid)&&((Map<?,?>)valid.get("result")).get("max_rows").equals(100)&&((Map<?,?>)valid.get("result")).get("timeout_ms").equals(1500),"default bounds");
        check(code(service.call(request("query.read",Map.of("sql","SELECT * FROM customers","max_rows",1001)))).equals("INVALID_ARGUMENT"),"max rows limit");
        check(code(service.call(request("query.read",Map.of("sql","SELECT * FROM customers","timeout_ms",0)))).equals("INVALID_ARGUMENT"),"timeout limit");
        check(code(service.call(request("query.read",Map.of("sql","SELECT * FROM customers","parameters",List.of(Map.of("x",1)))))).equals("INVALID_ARGUMENT"),"non-scalar parameter denied");
        check(code(service.call(request("query.read",Map.of("sql","SELECT * FROM customers","parameters",List.of(Double.NaN))))).equals("INVALID_ARGUMENT"),"NaN parameter denied");
        check(code(service.call(request("query.read",Map.of("sql","SELECT * FROM customers","dsn","secret")))).equals("INVALID_ARGUMENT"),"agent cannot configure DSN");
        check(code(service.call(request("change.apply",Map.of()))).equals("METHOD_UNSUPPORTED"),"write unavailable");
        var error=service.call(request("query.read",Map.of("sql","connection error")));
        check(code(error).equals("SOURCE_UNAVAILABLE")&&!error.toString().contains("credentials"),"database exception redacted");
        var wrong=request("schema.list",Map.of());wrong.put("version","2");check(code(service.call(wrong)).equals("VERSION_UNSUPPORTED"),"wrong version");
        check(code(service.call(null)).equals("INVALID_ARGUMENT"),"null request");
        check(JsonSize.upper(List.of("한글", "\n", "\""))>=21,"JSON bound covers escaped unicode");
        System.out.println("Java local assertions passed: "+passed);
    }
}
