package io.dbnavi;
import java.io.*;
import java.util.*;
import java.util.function.Supplier;
import static io.dbnavi.ReadService.*;

/** One UTF-8 JSON document per process; stdout contains exactly one response. */
public final class WireMain {
    static Map<String,Object> error(String id,String code,String message){return obj("version",VERSION,"request_id",id,"ok",false,"error",obj("code",code,"message",message));}
    static byte[] handle(byte[] raw,Supplier<ReadService> service){
        Object request;
        try{request=WireJson.read(raw);}catch(IllegalArgumentException e){return WireJson.write(error(null,"INVALID_ARGUMENT","Invalid or oversized JSON request"));}
        Map<?,?> map=request instanceof Map<?,?> m?m:null;
        String id=map!=null&&map.get("request_id") instanceof String s&&!s.isEmpty()&&s.codePointCount(0,s.length())<=128?s:null;
        Map<String,Object> response;
        try{response=service.get().call(map);}catch(Failure e){response=error(id,"SOURCE_UNAVAILABLE","Invalid local source configuration");}catch(RuntimeException e){response=error(id,"SOURCE_UNAVAILABLE","Local execution failed");}
        try{return WireJson.write(response);}catch(IllegalArgumentException e){return WireJson.write(error(id,"RESULT_LIMIT","Response cannot be encoded within wire limits"));}
    }
    public static void main(String[] args)throws IOException{
        byte[] result=handle(System.in.readNBytes(WireJson.MAX_INPUT+1),()->new ReadService(PostgresAdapter.fromEnvironment()));
        System.out.write(result);System.out.write('\n');System.out.flush();
    }
}
