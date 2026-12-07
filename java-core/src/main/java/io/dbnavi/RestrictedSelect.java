package io.dbnavi;
import java.util.*;
import java.util.regex.*;
import static io.dbnavi.ReadService.*;

/** A deliberately narrow PostgreSQL SELECT subset. Reconstructs SQL from validated tokens. */
public final class RestrictedSelect {
    public record Plan(String table,List<String> projection,boolean count,List<Predicate> filters,String order,boolean descending) {
        public String compile(String schema,Set<String> columns){
            if(!count){for(String c:projection)if(!columns.contains(c))throw denied();}
            for(Predicate p:filters)if(!columns.contains(p.column()))throw denied();
            if(order!=null&&(count||!columns.contains(order)))throw denied();
            String select=count?"pg_catalog.count(*) AS count":projection.isEmpty()?String.join(", ",columns.stream().map(RestrictedSelect::quote).toList()):String.join(", ",projection.stream().map(RestrictedSelect::quote).toList());
            if(select.isEmpty())throw denied();
            StringBuilder q=new StringBuilder("SELECT ").append(select).append(" FROM ONLY ").append(quote(schema)).append('.').append(quote(table));
            for(int i=0;i<filters.size();i++){var p=filters.get(i);q.append(i==0?" WHERE ":" AND ").append(quote(p.column())).append(' ').append(p.operator()).append(" ?");}
            if(order!=null)q.append(" ORDER BY ").append(quote(order)).append(descending?" DESC":" ASC");
            return q.append(" LIMIT ?").toString();
        }
    }
    public record Predicate(String column,String operator){}
    static String quote(String identifier){return '"'+identifier.replace("\"","\"\"")+'"';}
    static Failure denied(){return fail("SQL_DENIED","SQL is outside the restricted SELECT profile or allowed objects");}
    private static final String ID="[a-z_][a-z0-9_]{0,62}";
    private static final Pattern MAIN=Pattern.compile("(?i)^SELECT\\s+(\\*|COUNT\\s*\\(\\s*\\*\\s*\\)|"+ID+"(?:\\s*,\\s*"+ID+"){0,127})\\s+FROM\\s+("+ID+")(?:\\s+WHERE\\s+(.+?))?(?:\\s+ORDER\\s+BY\\s+("+ID+")(?:\\s+(ASC|DESC))?)?$");
    private static final Pattern FILTER=Pattern.compile("(?i)^ ("+ID+")\\s*(<=|>=|<>|=|<|>)\\s*\\?$");
    public static boolean validIdentifier(String s){return s!=null&&s.matches(ID);}
    public static Plan parse(String sql,Set<String> allowed,int parameterCount){
        // No comments, semicolons, quoted identifiers, literals, joins, subqueries, functions (except count), or raw LIMIT.
        if(sql==null||sql.length()>MAX_SQL_BYTES)throw denied();
        var m=MAIN.matcher(sql.strip()); if(!m.matches())throw denied();
        String table=m.group(2).toLowerCase(Locale.ROOT); if(!allowed.contains(table))throw denied();
        String p=m.group(1).toLowerCase(Locale.ROOT);boolean count=p.startsWith("count")&&p.contains("(");
        List<String> projection=count||p.equals("*")?List.of():Arrays.stream(p.split(",")).map(String::strip).toList();
        List<Predicate> filters=new ArrayList<>();
        if(m.group(3)!=null)for(String f:m.group(3).split("(?i)\\s+AND\\s+",-1)){
            var fm=FILTER.matcher(" "+f.strip());if(!fm.matches())throw denied();
            filters.add(new Predicate(fm.group(1).toLowerCase(Locale.ROOT),fm.group(2)));
        }
        if(filters.size()!=parameterCount)throw fail("INVALID_ARGUMENT","Parameter count does not match placeholders");
        return new Plan(table,projection,count,List.copyOf(filters),m.group(4)==null?null:m.group(4).toLowerCase(Locale.ROOT),"DESC".equalsIgnoreCase(m.group(5)));
    }
}
