package io.dbnavi;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.DateTimeException;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;
import static io.dbnavi.ReadService.*;

/** Draft value codec over trusted PostgreSQL built-in textual results; never parse arbitrary SQL. */
public final class CanonicalValues {
    public static final String PROFILE = "canonical-values/0.1-draft";
    static final Set<String> TYPES = Set.of("numeric","date","time","timestamp","timestamptz","json","jsonb");
    private static final Pattern DECIMAL=Pattern.compile("-?(?:0|[1-9][0-9]*)(?:\\.[0-9]+)?");
    private static final Pattern DATE=Pattern.compile("[0-9]{4}-[0-9]{2}-[0-9]{2}");
    private static final Pattern TIME=Pattern.compile("[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\\.[0-9]{1,6})?");
    private CanonicalValues(){}
    private static Failure invalid(){return fail("QUERY_FAILED","Value cannot be represented by the canonical value profile");}
    private static String date(String text){
        if(!DATE.matcher(text).matches()||text.startsWith("0000"))throw invalid();
        return LocalDate.parse(text).toString();
    }
    private static String time(String text){
        if(!TIME.matcher(text).matches())throw invalid();
        var t=LocalTime.parse(text);
        return String.format(Locale.ROOT,"%02d:%02d:%02d.%06d",t.getHour(),t.getMinute(),t.getSecond(),t.getNano()/1000);
    }
    private static String timestamp(String text,boolean utc){
        if(utc){
            // The PostgreSQL adapter selects UTC for this transaction. Do not
            // accept or silently reinterpret a non-UTC driver representation.
            if(text.endsWith("+00:00"))text=text.substring(0,text.length()-6);
            else if(text.endsWith("+0000"))text=text.substring(0,text.length()-5);
            else if(text.endsWith("+00"))text=text.substring(0,text.length()-3);
            else if(text.endsWith("Z"))text=text.substring(0,text.length()-1);
            else throw invalid();
        }
        if(text.length()<12||(text.charAt(10)!=' '&&text.charAt(10)!='T'))throw invalid();
        return date(text.substring(0,10))+"T"+time(text.substring(11))+(utc?"Z":"");
    }
    public static Object encodeNativeText(String nativeType,String text){
        if(!TYPES.contains(nativeType))throw invalid();
        if(text==null)return null; // SQL NULL; a JSON value of null is the string "null".
        if(text.getBytes(StandardCharsets.UTF_8).length>MAX_RESULT_BYTES)throw fail("RESULT_LIMIT","Canonical value exceeds size limit");
        try{
            return switch(nativeType){
                case "numeric" -> {
                    if(!DECIMAL.matcher(text).matches())throw invalid();
                    int digits=text.length()-(text.startsWith("-")?1:0)-(text.indexOf('.')>=0?1:0);
                    if(digits>1024)throw fail("RESULT_LIMIT","Decimal exceeds digit limit");
                    var n=new BigDecimal(text);
                    yield obj("type","decimal","value",n.toPlainString(),"scale",n.scale());
                }
                case "date" -> obj("type","date","value",date(text));
                case "time" -> obj("type","time","value",time(text));
                case "timestamp" -> obj("type","timestamp","value",timestamp(text,false));
                case "timestamptz" -> obj("type","timestamp_with_timezone","value",timestamp(text,true));
                // json and jsonb have already been validated by the trusted database.
                // Preserve returned text, including duplicate keys in json and large
                // numbers. Do not parse through a floating-point JSON codec.
                case "json","jsonb" -> obj("type","json","format",nativeType,"value",text);
                default -> throw invalid();
            };
        }catch(DateTimeException|NumberFormatException e){throw invalid();}
    }
}
