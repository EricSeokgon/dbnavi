package io.dbnavi;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.*;
import java.time.Instant;
import java.util.*;
import static io.dbnavi.ReadService.*;

/** Internal trusted-local worker, not a Core Read operation or authorization boundary. */
public final class PostgresSandboxMain {
    private static final String TABLE="dbnavi_write_demo.write_items";
    private static final String RECEIPTS="dbnavi_write_demo.dbnavi_write_receipts";
    private static final List<String> RECEIPT_FIELDS=List.of("plan_id","attempt_id","plan_digest","source_binding","write_policy_fingerprint");
    private static final String URL_PATTERN="jdbc:postgresql://(?:localhost|127\\.0\\.0\\.1):[0-9]{1,5}/dbnavi_test";
    private static final String READ_ROLE="dbnavi_reader", WRITE_ROLE="dbnavi_writer";
    private static Failure denied(){return fail("SQL_DENIED","PostgreSQL synthetic sandbox policy denied operation");}
    private static void check(boolean ok){if(!ok)throw denied();}
    private static String env(String name){String s=System.getenv(name);check(s!=null&&!s.isEmpty());return s;}
    private static String url(){
        String u=env("DBNAVI_JDBC_URL");
        check(u.matches(URL_PATTERN)&&"dbnavi_write_demo".equals(env("DBNAVI_DB_SCHEMA"))
            &&"write_items".equals(env("DBNAVI_ALLOWED_TABLES"))&&READ_ROLE.equals(env("DBNAVI_DB_USER")));
        return u;
    }
    private static Connection open(boolean write)throws SQLException{
        String u=url();
        String user=write?env("DBNAVI_WRITE_DB_USER"):env("DBNAVI_DB_USER");
        check(user.equals(write?WRITE_ROLE:READ_ROLE));
        Properties p=new Properties();p.setProperty("user",user);
        p.setProperty("password",env(write?"DBNAVI_WRITE_DB_PASSWORD":"DBNAVI_DB_PASSWORD"));
        p.setProperty("connectTimeout","5");p.setProperty("socketTimeout","6");
        p.setProperty("readOnlyMode","transaction");p.setProperty("preferQueryMode","extended");
        Connection c=DriverManager.getConnection(u,p);
        try{
            c.setReadOnly(!write);c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);c.setAutoCommit(false);
            try(Statement s=c.createStatement()){
                s.execute(write?"SET TRANSACTION READ WRITE":"SET TRANSACTION READ ONLY");
                s.execute("SET LOCAL search_path = pg_catalog");
                s.execute("SET LOCAL statement_timeout = '3000ms'");
                s.execute("SET LOCAL lock_timeout = '1500ms'");
                s.execute("SET LOCAL idle_in_transaction_session_timeout = '5000ms'");
                s.execute("SET LOCAL synchronous_commit = on");
            }
            return c;
        }catch(SQLException|RuntimeException e){try{c.close();}catch(SQLException ignored){}throw e;}
    }
    private static void role(Connection c,boolean write)throws SQLException{
        String sql="""
            SELECT current_database(),current_user,session_user,current_setting('transaction_read_only'),
                   r.rolsuper,r.rolcreaterole,r.rolcreatedb,r.rolreplication,r.rolbypassrls,
                   EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member=r.oid)
            FROM pg_catalog.pg_roles r WHERE r.rolname=current_user
            """;
        try(Statement s=c.createStatement();ResultSet r=s.executeQuery(sql)){
            String expected=write?WRITE_ROLE:READ_ROLE;
            check(r.next()&&"dbnavi_test".equals(r.getString(1))&&expected.equals(r.getString(2))
                  &&expected.equals(r.getString(3))&&(write?"off":"on").equals(r.getString(4)));
            for(int i=5;i<=10;i++)check(!r.getBoolean(i));
            check(!r.next());
        }
    }
    private static String hash(String s){
        try{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8)));}
        catch(java.security.NoSuchAlgorithmException e){throw new IllegalStateException(e);}
    }
    private static String schema(Connection c,boolean write)throws SQLException{
        // Lock before catalog validation, including prevention of competing table
        // writes and conflicting schema changes for the write transaction.
        role(c,write);
        try(Statement s=c.createStatement()){
            s.execute("LOCK TABLE ONLY "+TABLE+(write?" IN SHARE ROW EXCLUSIVE MODE":" IN ACCESS SHARE MODE"));
            s.execute("LOCK TABLE ONLY "+RECEIPTS+(write?" IN ROW EXCLUSIVE MODE":" IN ACCESS SHARE MODE"));
        }
        long oid;String marker;long dbOid;
        String sql="""
            SELECT c.oid::bigint,pg_catalog.obj_description(c.oid,'pg_class'),
                   (SELECT oid::bigint FROM pg_catalog.pg_database WHERE datname=current_database())
            FROM pg_catalog.pg_class c
            JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_catalog.pg_am am ON am.oid=c.relam
            WHERE n.nspname='dbnavi_write_demo' AND c.relname='write_items'
              AND c.relkind='r' AND c.relpersistence='p' AND am.amname='heap'
              AND NOT c.relispartition AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
              AND NOT c.relhasrules AND NOT c.relhastriggers AND c.reloptions IS NULL
              AND NOT pg_catalog.pg_has_role(c.relowner,'MEMBER')
              AND NOT pg_catalog.pg_has_role(n.nspowner,'MEMBER')
              AND NOT pg_catalog.has_schema_privilege(n.oid,'CREATE')
              AND pg_catalog.has_schema_privilege(n.oid,'USAGE')
              AND pg_catalog.has_table_privilege(c.oid,'SELECT')
              AND NOT pg_catalog.has_any_column_privilege(c.oid,'INSERT')
              AND NOT pg_catalog.has_table_privilege(c.oid,'DELETE')
              AND NOT pg_catalog.has_table_privilege(c.oid,'TRUNCATE')
              AND NOT pg_catalog.has_table_privilege(c.oid,'TRIGGER')
              AND NOT pg_catalog.has_any_column_privilege(c.oid,'REFERENCES')
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_inherits i WHERE i.inhrelid=c.oid OR i.inhparent=c.oid)
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_trigger t WHERE t.tgrelid=c.oid)
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_rewrite t WHERE t.ev_class=c.oid)
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_constraint f WHERE f.contype='f' AND (f.conrelid=c.oid OR f.confrelid=c.oid))
              AND pg_catalog.has_any_column_privilege(c.oid,'UPDATE')=?
            """;
        try(PreparedStatement s=c.prepareStatement(sql)){
            s.setBoolean(1,write);
            try(ResultSet r=s.executeQuery()){
                check(r.next());oid=r.getLong(1);marker=r.getString(2);dbOid=r.getLong(3);
                check(marker!=null&&marker.matches("dbnavi-synthetic-write-v2:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")&&!r.next());
            }
        }
        if(write){
            try(PreparedStatement s=c.prepareStatement("SELECT pg_catalog.has_table_privilege(?::oid,'UPDATE')")){
                s.setLong(1,oid);try(ResultSet r=s.executeQuery()){check(r.next()&&r.getBoolean(1));}
            }
        }
        // Exact physical columns, built-in types, no defaults/generated/identity
        // columns or dropped columns. Default text collation only.
        try(PreparedStatement s=c.prepareStatement("""
            SELECT a.attname,a.atttypid::bigint,a.attnotnull,a.atttypmod,a.attisdropped,
                   a.atthasdef,a.attidentity,a.attgenerated,a.attcollation=t.typcollation
            FROM pg_catalog.pg_attribute a
            JOIN pg_catalog.pg_type t ON t.oid=a.atttypid
            WHERE a.attrelid=?::oid AND a.attnum>0 ORDER BY a.attnum
            """)){
            s.setLong(1,oid);
            try(ResultSet r=s.executeQuery()){
                String[] names={"id","label","amount"};long[] types={20,25,20};
                for(int i=0;i<3;i++)check(r.next()&&names[i].equals(r.getString(1))&&types[i]==r.getLong(2)
                    &&r.getBoolean(3)&&r.getInt(4)==-1&&!r.getBoolean(5)&&!r.getBoolean(6)
                    &&r.getString(7).isEmpty()&&r.getString(8).isEmpty()&&r.getBoolean(9));
                check(!r.next());
            }
        }
        try(PreparedStatement s=c.prepareStatement("""
            SELECT contype,pg_catalog.pg_get_constraintdef(oid),convalidated,condeferrable,condeferred
            FROM pg_catalog.pg_constraint WHERE conrelid=?::oid ORDER BY contype
            """)){
            s.setLong(1,oid);
            try(ResultSet r=s.executeQuery()){
                check(r.next()&&"c".equals(r.getString(1))&&"CHECK ((amount >= 0))".equals(r.getString(2))
                      &&r.getBoolean(3)&&!r.getBoolean(4)&&!r.getBoolean(5));
                check(r.next()&&"p".equals(r.getString(1))&&"PRIMARY KEY (id)".equals(r.getString(2))
                      &&r.getBoolean(3)&&!r.getBoolean(4)&&!r.getBoolean(5)&&!r.next());
            }
        }
        try(PreparedStatement s=c.prepareStatement("""
            SELECT pg_catalog.pg_get_indexdef(indexrelid),indisvalid,indisready,indislive,indisprimary,indimmediate
            FROM pg_catalog.pg_index WHERE indrelid=?::oid
            """)){
            s.setLong(1,oid);
            try(ResultSet r=s.executeQuery()){
                check(r.next()&&"CREATE UNIQUE INDEX write_items_pkey ON dbnavi_write_demo.write_items USING btree (id)".equals(r.getString(1)));
                for(int i=2;i<=6;i++)check(r.getBoolean(i));
                check(!r.next());
            }
        }
        long receiptOid=receiptSchema(c,write);
        return hash(url()+"\n"+dbOid+"\n"+oid+"\n"+marker+"\n"+receiptOid);
    }
    private static long receiptSchema(Connection c,boolean write)throws SQLException{
        long oid;
        try(PreparedStatement s=c.prepareStatement("""
            SELECT c.oid::bigint
            FROM pg_catalog.pg_class c
            JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_catalog.pg_am am ON am.oid=c.relam
            WHERE n.nspname='dbnavi_write_demo' AND c.relname='dbnavi_write_receipts'
              AND c.relkind='r' AND c.relpersistence='p' AND am.amname='heap'
              AND NOT c.relispartition AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
              AND NOT c.relhasrules AND NOT c.relhastriggers AND c.reloptions IS NULL
              AND NOT pg_catalog.pg_has_role(c.relowner,'MEMBER')
              AND NOT pg_catalog.pg_has_role(n.nspowner,'MEMBER')
              AND NOT pg_catalog.has_schema_privilege(n.oid,'CREATE')
              AND pg_catalog.has_schema_privilege(n.oid,'USAGE')
              AND pg_catalog.has_table_privilege(c.oid,'SELECT')
              AND pg_catalog.has_table_privilege(c.oid,'INSERT')=?
              AND pg_catalog.has_any_column_privilege(c.oid,'INSERT')=?
              AND NOT pg_catalog.has_any_column_privilege(c.oid,'UPDATE')
              AND NOT pg_catalog.has_table_privilege(c.oid,'DELETE')
              AND NOT pg_catalog.has_table_privilege(c.oid,'TRUNCATE')
              AND NOT pg_catalog.has_table_privilege(c.oid,'TRIGGER')
              AND NOT pg_catalog.has_any_column_privilege(c.oid,'REFERENCES')
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_inherits i WHERE i.inhrelid=c.oid OR i.inhparent=c.oid)
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_trigger t WHERE t.tgrelid=c.oid)
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_rewrite t WHERE t.ev_class=c.oid)
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_constraint f WHERE f.contype='f' AND (f.conrelid=c.oid OR f.confrelid=c.oid))
            """)){
            s.setBoolean(1,write);s.setBoolean(2,write);
            try(ResultSet r=s.executeQuery()){check(r.next());oid=r.getLong(1);check(!r.next());}
        }
        try(PreparedStatement s=c.prepareStatement("""
            SELECT a.attname,a.atttypid::bigint,a.attnotnull,a.atttypmod,a.attisdropped,
                   a.atthasdef,a.attidentity,a.attgenerated,a.attcollation=t.typcollation
            FROM pg_catalog.pg_attribute a JOIN pg_catalog.pg_type t ON t.oid=a.atttypid
            WHERE a.attrelid=?::oid AND a.attnum>0 ORDER BY a.attnum
            """)){
            s.setLong(1,oid);
            try(ResultSet r=s.executeQuery()){
                for(String name:RECEIPT_FIELDS)check(r.next()&&name.equals(r.getString(1))&&r.getLong(2)==25
                    &&r.getBoolean(3)&&r.getInt(4)==-1&&!r.getBoolean(5)&&!r.getBoolean(6)
                    &&r.getString(7).isEmpty()&&r.getString(8).isEmpty()&&r.getBoolean(9));
                check(!r.next());
            }
        }
        try(PreparedStatement s=c.prepareStatement("""
            SELECT contype,pg_catalog.pg_get_constraintdef(oid),convalidated,condeferrable,condeferred
            FROM pg_catalog.pg_constraint WHERE conrelid=?::oid ORDER BY contype
            """)){
            s.setLong(1,oid);
            try(ResultSet r=s.executeQuery()){
                check(r.next()&&"p".equals(r.getString(1))&&"PRIMARY KEY (plan_id)".equals(r.getString(2))
                    &&r.getBoolean(3)&&!r.getBoolean(4)&&!r.getBoolean(5));
                check(r.next()&&"u".equals(r.getString(1))&&"UNIQUE (attempt_id)".equals(r.getString(2))
                    &&r.getBoolean(3)&&!r.getBoolean(4)&&!r.getBoolean(5)&&!r.next());
            }
        }
        try(PreparedStatement s=c.prepareStatement("""
            SELECT pg_catalog.pg_get_indexdef(indexrelid),indisvalid,indisready,indislive,indisunique,indimmediate
            FROM pg_catalog.pg_index WHERE indrelid=?::oid
            """)){
            s.setLong(1,oid);
            var actual=new HashSet<String>();
            try(ResultSet r=s.executeQuery()){
                while(r.next()){
                    check(actual.size()<2&&actual.add(r.getString(1)));
                    for(int i=2;i<=6;i++)check(r.getBoolean(i));
                }
            }
            check(actual.equals(Set.of(
                "CREATE UNIQUE INDEX dbnavi_write_receipts_pkey ON "+RECEIPTS+" USING btree (plan_id)",
                "CREATE UNIQUE INDEX dbnavi_write_receipts_attempt_id_key ON "+RECEIPTS+" USING btree (attempt_id)")));
        }
        return oid;
    }
    private static List<String> receipt(Object raw){
        check(raw instanceof Map<?,?>);
        Map<?,?> r=(Map<?,?>)raw;
        check(r.keySet().equals(Set.copyOf(RECEIPT_FIELDS)));
        var values=new ArrayList<String>();
        for(int i=0;i<RECEIPT_FIELDS.size();i++){
            Object v=r.get(RECEIPT_FIELDS.get(i));
            check(v instanceof String);
            String s=(String)v;
            check(i<2?s.matches("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")&&
                      !s.equals("00000000-0000-0000-0000-000000000000"):s.matches("[0-9a-f]{64}"));
            values.add(s);
        }
        return values;
    }
    private static Map<String,Object> receiptEvidence(Object raw)throws SQLException{
        var values=receipt(raw);
        try(Connection c=open(false)){
            check(schema(c,false).equals(values.get(3)));
            String sql="SELECT (plan_id=? AND attempt_id=? AND plan_digest=? AND source_binding=? AND write_policy_fingerprint=?) "
                     +"FROM ONLY "+RECEIPTS+" WHERE plan_id=? OR attempt_id=? LIMIT 2";
            String evidence;
            try(PreparedStatement s=c.prepareStatement(sql)){
                for(int i=0;i<5;i++)s.setString(i+1,values.get(i));
                s.setString(6,values.get(0));s.setString(7,values.get(1));
                try(ResultSet r=s.executeQuery()){
                    if(!r.next())evidence="ABSENT";
                    else {boolean same=r.getBoolean(1);evidence=same&&!r.next()?"MATCHED":"MISMATCH";}
                }
            }
            c.rollback();
            return obj("evidence",evidence);
        }
    }
    private static long integer(Object v){
        check(v instanceof String s&&s.matches("(?:0|-?[1-9][0-9]{0,18})"));
        try{return Long.parseLong((String)v);}catch(NumberFormatException e){throw denied();}
    }
    private static void expiry(Instant expires){check(Instant.now().isBefore(expires));}
    private record Row(long id,String label,long amount){}
    private static Row row(Connection c,long id,boolean lock)throws SQLException{
        try(PreparedStatement s=c.prepareStatement("SELECT id,label,amount FROM ONLY "+TABLE+" WHERE id=?"+(lock?" FOR UPDATE":""))){
            s.setLong(1,id);
            try(ResultSet r=s.executeQuery()){
                check(r.next());Row v=new Row(r.getLong(1),r.getString(2),r.getLong(3));
                check(v.id()==id&&v.label()!=null&&v.label().getBytes(StandardCharsets.UTF_8).length<=1024&&!r.next());
                return v;
            }
        }
    }
    private static Map<String,Object> result(String state,String code){return obj("apply_state",state,"outcome_code",code);}
    private static Map<String,Object> apply(Map<?,?> p){
        Connection c=null;boolean committing=false;
        try{
            check(p.keySet().equals(Set.of("identity","id","old_amount","new_amount","expires_at","receipt")));
            var receipt=receipt(p.get("receipt"));
            check(receipt.get(3).equals(p.get("identity")));
            check(p.get("identity") instanceof String s&&s.matches("[0-9a-f]{64}"));
            long id=integer(p.get("id")),old=integer(p.get("old_amount")),next=integer(p.get("new_amount"));
            check(old!=next&&p.get("expires_at") instanceof String);
            Instant expires=Instant.parse((String)p.get("expires_at"));expiry(expires);
            c=open(true);
            check(schema(c,true).equals(p.get("identity")));expiry(expires);
            Row before=row(c,id,true);check(before.amount()==old);expiry(expires);
            try(PreparedStatement s=c.prepareStatement("UPDATE ONLY "+TABLE+" SET amount=? WHERE id=? AND amount=?")){
                s.setLong(1,next);s.setLong(2,id);s.setLong(3,old);check(s.executeUpdate()==1);
            }
            check(row(c,id,false).equals(new Row(id,before.label(),next)));
            // The business update and unique evidence are committed together.
            try(PreparedStatement s=c.prepareStatement("INSERT INTO "+RECEIPTS+
                    " (plan_id,attempt_id,plan_digest,source_binding,write_policy_fingerprint) VALUES(?,?,?,?,?)")){
                for(int i=0;i<5;i++)s.setString(i+1,receipt.get(i));
                check(s.executeUpdate()==1);
            }
            expiry(expires);committing=true;c.commit();
            return result("APPLIED","COMMITTED");
        }catch(SQLException|RuntimeException e){
            if(c!=null){try{c.rollback();}catch(SQLException ignored){return result("COMMIT_UNKNOWN","COMMIT_UNKNOWN");}}
            if(committing)return result("COMMIT_UNKNOWN","COMMIT_UNKNOWN");
            return result("ROLLED_BACK",e instanceof Failure?"STALE_OR_DENIED":"CONSTRAINT_OR_QUERY_FAILED");
        }finally{if(c!=null)try{c.close();}catch(SQLException ignored){}}
    }
    public static void main(String[] args)throws Exception{
        Map<String,Object> out;
        try{
            if(args.length==1&&args[0].equals("inspect")){
                try(Connection c=open(false)){String identity=schema(c,false);c.rollback();out=obj("identity",identity);}
            }else if(args.length==1&&args[0].equals("receipt")){
                out=receiptEvidence(WireJson.read(System.in.readNBytes(32769)));
            }else if(args.length==1&&args[0].equals("apply")){
                Object raw=WireJson.read(System.in.readNBytes(32769));
                check(raw instanceof Map<?,?>);
                out=apply((Map<?,?>)raw);
            }else throw denied();
        }catch(SQLException|RuntimeException e){out=obj("error","SANDBOX_UNAVAILABLE");}
        System.out.write(WireJson.write(out));System.out.write('\n');System.out.flush();
    }
}
