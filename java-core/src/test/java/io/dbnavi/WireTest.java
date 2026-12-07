package io.dbnavi;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static io.dbnavi.ReadService.*;
public final class WireTest {
    static int passed;
    static void check(boolean value,String label){if(!value)throw new AssertionError(label);passed++;System.out.println("PASS "+label);}
    static byte[] raw(String s){return s.getBytes(StandardCharsets.UTF_8);}
    static Map<?,?> run(byte[] input){return (Map<?,?>)WireJson.read(WireMain.handle(input,()->new ReadService(new Adapter(){
        public Map<String,Object> capabilities(){return obj("read_only",true);}
        public Map<String,Object> listObjects(){return obj("objects",List.of());}
        public Map<String,Object> describe(String name){return obj("name",name);}
        public Map<String,Object> query(String sql,List<?> parameters,int maxRows,int timeoutMs){return obj("parameters",parameters,"max_rows",maxRows,"timeout_ms",timeoutMs);}
    })));}
    static String req(String method,String params){return "{\"version\":\"0.1.0-draft\",\"request_id\":\"wire-1\",\"method\":\""+method+"\",\"params\":"+params+"}";}
    static void denied(byte[] raw,String label){var r=run(raw);check(Boolean.FALSE.equals(r.get("ok"))&&"INVALID_ARGUMENT".equals(((Map<?,?>)r.get("error")).get("code")),label);}
    public static void main(String[] args){
        var r=run(raw(req("schema.describe","{\"name\":\"한글 😀\"}")));check(Boolean.TRUE.equals(r.get("ok"))&&((Map<?,?>)r.get("result")).get("name").equals("한글 😀"),"UTF-8 roundtrip");
        r=run(raw(req("query.read","{\"sql\":\"SELECT * FROM customers\",\"parameters\":[null,true,-9223372036854775808,1.5],\"max_rows\":1}")));check(Boolean.TRUE.equals(r.get("ok"))&&((Map<?,?>)r.get("result")).get("max_rows").equals(1L),"numeric and null parameter roundtrip");
        check(Boolean.TRUE.equals(run(raw("\ufeff"+req("capabilities.get","{}"))).get("ok")),"UTF-8 BOM accepted");
        String[] bad={"{} {}","{\"a\":1,\"a\":2}","{\"a\":{\"x\":0,\"x\":null}}","[NaN]","[1e999]","[9223372036854775808]","[01]","[1.]","[+1]","[true,]","{\"x\":\"\\ud800\"}","[".repeat(40)+"0"+"]".repeat(40),"[]","{\"a\":\"a\nb\"}"};
        for(int i=0;i<bad.length;i++)denied(raw(bad[i]),"invalid wire fixture "+i);
        denied(new byte[]{(byte)0xc0,(byte)0xaf},"malformed UTF-8");
        denied(new byte[WireJson.MAX_INPUT+1],"oversized input");
        denied(raw(req("query.read","{\"sql\":\"SELECT * FROM customers\",\"max_rows\":true}")),"boolean is not integer limit");
        denied(raw(req("query.read","{\"sql\":\"SELECT * FROM customers\",\"max_rows\":1.0}")),"fractional token not integer limit");
        System.out.println("Java wire assertions passed: "+passed);
    }
}
