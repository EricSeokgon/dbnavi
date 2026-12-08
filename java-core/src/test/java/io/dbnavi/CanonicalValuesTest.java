package io.dbnavi;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

public final class CanonicalValuesTest {
    public static void main(String[] args)throws Exception{
        var fixtures=(List<?>)WireJson.read(Files.readAllBytes(Path.of(args[0])));
        int passed=0;
        for(Object raw:fixtures){
            var v=(Map<?,?>)raw;
            String nativeType=(String)v.get("native");
            try{
                Object actual=CanonicalValues.encodeNativeText(nativeType,(String)v.get("input"));
                if(v.containsKey("error")||!Arrays.equals(WireJson.write(actual),WireJson.write(v.get("expected"))))
                    throw new AssertionError("Wrong canonical value fixture "+passed);
            }catch(ReadService.Failure e){
                if(!e.code.equals(v.get("error")))throw new AssertionError("Wrong error fixture "+passed,e);
            }
            passed++;
        }
        System.out.println("PASS canonical value cross-runtime vectors: "+passed);
    }
}
