package io.dbnavi;
import java.util.*;
/** Conservative bound for ASCII-escaped JSON serialization, not a heap limit. */
final class JsonSize {
    static long upper(Object o){
        if(o==null)return 4;
        if(o instanceof String s){long n=2; for(int i=0;i<s.length();i++){char c=s.charAt(i); n+=c<32||c>=127?6:c=='"'||c=='\\'?2:1;}return n;}
        if(o instanceof Boolean)return 5;
        if(o instanceof Number)return 32;
        if(o instanceof List<?> l){long n=2; for(var v:l)n+=upper(v)+1;return n;}
        if(o instanceof Map<?,?> m){long n=2; for(var e:m.entrySet())n+=upper(e.getKey())+upper(e.getValue())+2;return n;}
        throw ReadService.fail("QUERY_FAILED","Unsupported value type");
    }
}
