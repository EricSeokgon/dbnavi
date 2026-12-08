package io.dbnavi;

import java.nio.charset.StandardCharsets;
import java.util.*;
import java.sql.SQLException;

/** Transport-independent draft Core Read contract. No model or transport dependency. */
public final class ReadService {
    public static final String VERSION = "0.1.0-draft";
    public static final int MAX_ROWS=1000, MAX_TIMEOUT_MS=5000, MAX_SQL_BYTES=16384, MAX_RESULT_BYTES=262144;
    public interface Adapter {
        Map<String,Object> capabilities();
        Map<String,Object> listObjects() throws SQLException;
        Map<String,Object> describe(String name) throws SQLException;
        Map<String,Object> query(String sql,List<?> parameters,int maxRows,int timeoutMs) throws SQLException;
        default Map<String,Object> relational(Map<?,?> plan)throws SQLException{throw fail("METHOD_UNSUPPORTED","Relational read is not enabled");}
        default Map<String,Object> explain(Map<?,?> plan)throws SQLException{throw fail("METHOD_UNSUPPORTED","Query explain is not enabled");}
    }
    public static final class Failure extends RuntimeException {
        public final String code;
        public Failure(String code,String message){ super(message); this.code=code; }
    }
    static Failure fail(String code,String message){return new Failure(code,message);}
    static void require(boolean condition,String message){if(!condition)throw fail("INVALID_ARGUMENT",message);}
    static Map<String,Object> obj(Object... kv){
        var m=new LinkedHashMap<String,Object>();
        for(int i=0;i<kv.length;i+=2)m.put((String)kv[i],kv[i+1]);
        return m;
    }
    private final Adapter adapter;
    public ReadService(Adapter adapter){this.adapter=Objects.requireNonNull(adapter);}
    private static void fields(Map<?,?> p, Set<String> required,Set<String> optional){
        var allowed=new HashSet<>(required);allowed.addAll(optional);
        require(p.keySet().containsAll(required)&&allowed.containsAll(p.keySet()),"Missing or unknown parameters");
    }
    private static String str(Object o,int max,String name){
        require(o instanceof String s&&!s.isEmpty()&&s.codePointCount(0,s.length())<=max&&s.indexOf(0)<0,"Invalid "+name);
        return (String)o;
    }
    private static Object optional(Map<?,?> p,String key,Object value){return p.containsKey(key)?p.get(key):value;}
    private static int bounded(Object o,int max,String name){
        require(o instanceof Integer||o instanceof Long,"Invalid "+name);
        long n=((Number)o).longValue(); require(n>=1&&n<=max,"Invalid "+name);return (int)n;
    }
    public Map<String,Object> call(Map<?,?> request){
        Object id=request==null?null:request.get("request_id");
        String validId=id instanceof String s&&!s.isEmpty()&&s.codePointCount(0,s.length())<=128?s:null;
        try{
            require(request!=null&&request.keySet().equals(Set.of("version","request_id","method","params")),"Invalid request envelope");
            require(validId!=null,"Invalid request_id");
            if(!VERSION.equals(request.get("version")))throw fail("VERSION_UNSUPPORTED","Unsupported interface version");
            String method=str(request.get("method"),128,"method");
            require(request.get("params") instanceof Map<?,?>,"params must be an object");
            Map<?,?> p=(Map<?,?>)request.get("params");
            Map<String,Object> result=switch(method){
                case "capabilities.get" -> {fields(p,Set.of(),Set.of());yield adapter.capabilities();}
                case "schema.list" -> {fields(p,Set.of(),Set.of());yield adapter.listObjects();}
                case "schema.describe" -> {fields(p,Set.of("name"),Set.of());yield adapter.describe(str(p.get("name"),512,"name"));}
                case "query.relational" -> adapter.relational(p);
                case "query.explain" -> adapter.explain(p);
                case "query.read" -> {
                    fields(p,Set.of("sql"),Set.of("parameters","max_rows","timeout_ms"));
                    String sql=str(p.get("sql"),MAX_SQL_BYTES,"SQL");
                    require(sql.getBytes(StandardCharsets.UTF_8).length<=MAX_SQL_BYTES,"SQL exceeds byte limit");
                    Object a=optional(p,"parameters",List.of());
                    require(a instanceof List<?> l&&l.size()<=100,"Invalid parameters");
                    List<?> args=(List<?>)a;
                    for(Object v:args){require(v==null||v instanceof String||v instanceof Boolean||v instanceof Integer||v instanceof Long||(v instanceof Double d&&Double.isFinite(d)),"Invalid parameter scalar");}
                    require(JsonSize.upper(args)<=MAX_RESULT_BYTES,"Parameters exceed size budget");
                    yield adapter.query(sql,args,bounded(optional(p,"max_rows",100),MAX_ROWS,"max_rows"),bounded(optional(p,"timeout_ms",1500),MAX_TIMEOUT_MS,"timeout_ms"));
                }
                default -> throw fail("METHOD_UNSUPPORTED","Unsupported operation");
            };
            return obj("version",VERSION,"request_id",validId,"ok",true,"result",result);
        }catch(Failure f){return obj("version",VERSION,"request_id",validId,"ok",false,"error",obj("code",f.code,"message",f.getMessage()));}
        catch(SQLException e){return obj("version",VERSION,"request_id",validId,"ok",false,"error",obj("code","SOURCE_UNAVAILABLE","message","Configured source could not be accessed"));}
    }
}
