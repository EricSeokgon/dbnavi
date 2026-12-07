package io.dbnavi;

import java.io.*;
import java.nio.*;
import java.nio.charset.*;
import java.util.*;

/** Small, bounded draft JSON codec; only JSON values and signed long/finite double numbers. */
final class WireJson {
    static final int MAX_INPUT=524288, MAX_OUTPUT=1048576, MAX_DEPTH=32;
    static Object read(byte[] bytes) {
        if(bytes.length>MAX_INPUT)throw bad();
        try {
            String s=StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();
            if(s.startsWith("\ufeff"))s=s.substring(1);
            Parser p=new Parser(s);Object v=p.value(0);p.ws();if(p.i!=s.length())throw bad();return v;
        }catch(CharacterCodingException e){throw bad();}
    }
    private static IllegalArgumentException bad(){return new IllegalArgumentException("Invalid or unsupported JSON");}
    private static void unicode(String s){for(int i=0;i<s.length();i++){char c=s.charAt(i);if(Character.isHighSurrogate(c)){if(++i>=s.length()||!Character.isLowSurrogate(s.charAt(i)))throw bad();}else if(Character.isLowSurrogate(c))throw bad();}}
    private static final class Parser {
        final String s;int i;Parser(String s){this.s=s;}
        void ws(){while(i<s.length()&&" \t\r\n".indexOf(s.charAt(i))>=0)i++;}
        boolean take(char c){ws();if(i<s.length()&&s.charAt(i)==c){i++;return true;}return false;}
        void need(char c){if(!take(c))throw bad();}
        Object value(int depth){ws();if(depth>MAX_DEPTH||i==s.length())throw bad();char c=s.charAt(i);
            if(c=='{'){i++;var m=new LinkedHashMap<String,Object>();if(take('}'))return m;do{ws();String k=string();if(m.containsKey(k))throw bad();need(':');m.put(k,value(depth+1));}while(take(','));need('}');return m;}
            if(c=='['){i++;var a=new ArrayList<>();if(take(']'))return a;do{a.add(value(depth+1));}while(take(','));need(']');return a;}
            if(c=='"')return string();if(s.startsWith("true",i)){i+=4;return true;}if(s.startsWith("false",i)){i+=5;return false;}if(s.startsWith("null",i)){i+=4;return null;}return number();
        }
        String string(){if(i>=s.length()||s.charAt(i++)!='"')throw bad();StringBuilder b=new StringBuilder();while(i<s.length()){char c=s.charAt(i++);if(c=='"'){String v=b.toString();unicode(v);return v;}if(c<32)throw bad();if(c!='\\'){b.append(c);continue;}if(i>=s.length())throw bad();switch(s.charAt(i++)){case '"'->b.append('"');case '\\'->b.append('\\');case '/'->b.append('/');case 'b'->b.append('\b');case 'f'->b.append('\f');case 'n'->b.append('\n');case 'r'->b.append('\r');case 't'->b.append('\t');case 'u'->{if(i+4>s.length())throw bad();int n=0;for(int j=0;j<4;j++){char h=s.charAt(i++);int v=h>='0'&&h<='9'?h-'0':h>='a'&&h<='f'?h-'a'+10:h>='A'&&h<='F'?h-'A'+10:-1;if(v<0)throw bad();n=n*16+v;}b.append((char)n);}default->throw bad();}}throw bad();}
        boolean digit(){return i<s.length()&&s.charAt(i)>='0'&&s.charAt(i)<='9';}
        void digits(){if(!digit())throw bad();while(digit())i++;}
        Object number(){int start=i;if(i<s.length()&&s.charAt(i)=='-')i++;if(i<s.length()&&s.charAt(i)=='0')i++;else digits();boolean floating=false;if(i<s.length()&&s.charAt(i)=='.'){floating=true;i++;digits();}if(i<s.length()&&(s.charAt(i)=='e'||s.charAt(i)=='E')){floating=true;i++;if(i<s.length()&&(s.charAt(i)=='+'||s.charAt(i)=='-'))i++;digits();}String n=s.substring(start,i);if(n.length()>128)throw bad();try{if(!floating)return Long.valueOf(n);double d=Double.parseDouble(n);if(!Double.isFinite(d))throw bad();return d;}catch(NumberFormatException e){throw bad();}}
    }
    static byte[] write(Object v){var b=new StringBuilder();emit(b,v,0);if(b.length()>MAX_OUTPUT)throw bad();return b.toString().getBytes(StandardCharsets.US_ASCII);}
    private static void quoted(StringBuilder b,String s){unicode(s);b.append('"');for(int i=0;i<s.length();i++){char c=s.charAt(i);if(c=='"'||c=='\\')b.append('\\').append(c);else if(c<32||c>=127){b.append("\\u");for(int shift=12;shift>=0;shift-=4)b.append("0123456789abcdef".charAt((c>>shift)&15));}else b.append(c);}b.append('"');}
    private static void emit(StringBuilder b,Object v,int depth){if(depth>MAX_DEPTH||b.length()>MAX_OUTPUT)throw bad();if(v==null)b.append("null");else if(v instanceof String s)quoted(b,s);else if(v instanceof Boolean||v instanceof Byte||v instanceof Short||v instanceof Integer||v instanceof Long)b.append(v);else if(v instanceof Double||v instanceof Float){if(!Double.isFinite(((Number)v).doubleValue()))throw bad();b.append(v);}else if(v instanceof Map<?,?> m){b.append('{');boolean first=true;for(var e:m.entrySet()){if(!first)b.append(',');first=false;if(!(e.getKey() instanceof String k))throw bad();quoted(b,k);b.append(':');emit(b,e.getValue(),depth+1);}b.append('}');}else if(v instanceof List<?> l){b.append('[');boolean first=true;for(Object x:l){if(!first)b.append(',');first=false;emit(b,x,depth+1);}b.append(']');}else throw bad();}
}
