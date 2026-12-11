"""Private local connection profiles. No credential persistence or write authority."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sqlite3
from uuid import UUID, uuid4

from .audit import AuditStore, AuditedService
from .core import NaviError, SQLiteAdapter, Service
from .studio_client import StudioClient, SAFE_IDENT
from .wire import JdbcService, decode, encode

APP_ID=0x44424e50
MAX_PROFILES=100
MAX_CONFIG=32768
MAX_DB_BYTES=8*1024*1024
DDL="""CREATE TABLE studio_profiles (
    profile_id TEXT NOT NULL PRIMARY KEY,
    revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 2147483647),
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    config_json TEXT NOT NULL
) STRICT"""
URL=re.compile(r'jdbc:postgresql://(?:localhost|127\.0\.0\.1):([0-9]{1,5})/([a-zA-Z0-9_]{1,63})')
USER=re.compile(r'[a-zA-Z_][a-zA-Z0-9_]{0,62}')


class ProfileConfigError(NaviError):
    """A fixed local field key, never the rejected value or exception text."""
    def __init__(self,field=None):
        self.field=field if field in ('name','engine','allow_tables','db','jdbc_url',
                                     'user','schema','wire_jar','driver_jar',
                                     'java_executable','audit_db') else None
        super().__init__('INVALID_ARGUMENT','Invalid local connection profile')


def invalid(field=None):
    return ProfileConfigError(field)


def unavailable():
    return NaviError('SOURCE_UNAVAILABLE','Local profile store or configured source is unavailable')


def conflict():
    return NaviError('SQL_DENIED','Profile changed or name already exists; reload before editing')


def _text(value,limit,field=None):
    if not isinstance(value,str) or not 1<=len(value)<=limit or not value.isprintable():
        raise invalid(field)
    try:
        value.encode('utf-8')
    except UnicodeError:
        raise invalid(field) from None
    return value


def _path(value,field=None,*,resolve=True):
    p=Path(_text(value,4096,field))
    if not p.is_absolute():
        raise invalid(field)
    return str(p.resolve()) if resolve else value


def _same_file(left,right):
    return (left.resolve()==right.resolve() or
            (left.exists() and right.exists() and os.path.samefile(left,right)))


def _uuid(value):
    try:
        u=UUID(value)
        if u.int==0 or str(u)!=value:
            raise ValueError()
        return value
    except (ValueError,TypeError,AttributeError):
        raise invalid() from None


def _validate_config(config,*,resolve_paths):
    if not isinstance(config,dict):
        raise invalid()
    common={'name','engine','allow_tables'}
    engine=config.get('engine')
    fields={'db'} if engine=='sqlite' else {'jdbc_url','user','schema','wire_jar','driver_jar'} if engine=='jdbc' else None
    optional={'audit_db'}|({'java_executable'} if engine=='jdbc' else set())
    if fields is None:
        raise invalid('engine')
    if not (common|fields<=set(config)<=common|fields|optional):
        raise invalid()
    name=_text(config['name'],80,'name')
    if name!=name.strip():
        raise invalid('name')
    tables=config['allow_tables']
    if (not isinstance(tables,list) or not 1<=len(tables)<=100 or
            any(not isinstance(t,str) or not SAFE_IDENT.fullmatch(t) or t.startswith('sqlite_') for t in tables)
            or len(set(tables))!=len(tables)):
        raise invalid('allow_tables')
    out={'name':name,'engine':engine,'allow_tables':list(tables)}
    if engine=='sqlite':
        out['db']=_path(config['db'],'db',resolve=resolve_paths)
    else:
        url=_text(config['jdbc_url'],256,'jdbc_url')
        match=URL.fullmatch(url)
        if not match or not 1<=int(match.group(1))<=65535:
            raise invalid('jdbc_url')
        user=_text(config['user'],63,'user')
        schema=_text(config['schema'],63,'schema')
        if not USER.fullmatch(user):
            raise invalid('user')
        if not SAFE_IDENT.fullmatch(schema) or schema.startswith('pg_') or schema=='information_schema':
            raise invalid('schema')
        out.update(jdbc_url=url,user=user,schema=schema,
                   wire_jar=_path(config['wire_jar'],'wire_jar',resolve=resolve_paths),
                   driver_jar=_path(config['driver_jar'],'driver_jar',resolve=resolve_paths))
        if 'java_executable' in config:
            out['java_executable']=_path(config['java_executable'],'java_executable',resolve=resolve_paths)
    if 'audit_db' in config:
        out['audit_db']=_path(config['audit_db'],'audit_db',resolve=resolve_paths)
    try:
        encode(out,MAX_CONFIG)
    except (ValueError,TypeError,UnicodeError):
        raise invalid() from None
    return out


def validate_config_syntax(config):
    """Validate only input syntax and size; never resolve paths or inspect files.

    This does not establish that a file, runtime or source is available. Explicit
    save/open operations still use validate_config and the existing probe checks.
    """
    return _validate_config(config,resolve_paths=False)


def validate_config(config):
    """Return an independent canonical non-secret config; reject unknown fields."""
    return _validate_config(config,resolve_paths=True)


@dataclass(frozen=True)
class Profile:
    profile_id: str
    revision: int
    config: dict


def init_profile_store(path):
    path=Path(path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True)) as c,c:
            c.execute('PRAGMA trusted_schema=OFF')
            c.execute('PRAGMA synchronous=FULL')
            c.execute('PRAGMA journal_mode=DELETE')
            c.execute(f'PRAGMA application_id={APP_ID}')
            c.execute('PRAGMA user_version=1')
            c.execute(DDL)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


class ProfileStore:
    """Trusted operator-owned file; short transactions and revision-checked edits."""
    def __init__(self,path):
        self.path=Path(path).resolve(strict=True)
        if not self.path.is_file():
            raise unavailable()
        try:
            with closing(self._open(False)):
                pass
        except (sqlite3.Error,OSError):
            raise unavailable() from None

    def _open(self,write):
        c=sqlite3.connect(self.path.as_uri()+('?mode=rw' if write else '?mode=ro'),
                          uri=True,timeout=1.5)
        try:
            c.execute('PRAGMA trusted_schema=OFF')
            c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,1048576)
            c.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED,0)
            if (c.execute('PRAGMA application_id').fetchone()[0]!=APP_ID
                    or c.execute('PRAGMA user_version').fetchone()[0]!=1):
                raise unavailable()
            rows=c.execute('SELECT type,name,tbl_name,sql FROM sqlite_schema').fetchall()
            expected={
                ('table','studio_profiles','studio_profiles',' '.join(DDL.split())),
                ('index','sqlite_autoindex_studio_profiles_1','studio_profiles',None),
                ('index','sqlite_autoindex_studio_profiles_2','studio_profiles',None)}
            actual={(kind,name,table,' '.join(sql.split()) if sql is not None else None)
                    for kind,name,table,sql in rows}
            if actual!=expected or len(rows)!=len(expected):
                raise unavailable()
            pages=MAX_DB_BYTES//c.execute('PRAGMA page_size').fetchone()[0]
            if c.execute('PRAGMA page_count').fetchone()[0]>pages:
                raise unavailable()
            if write:
                c.execute('PRAGMA synchronous=FULL')
                if c.execute(f'PRAGMA max_page_count={pages}').fetchone()[0]!=pages:
                    raise unavailable()
            else:
                c.execute('PRAGMA query_only=ON')
            return c
        except BaseException:
            c.close()
            raise

    @contextmanager
    def _transaction(self):
        try:
            with closing(self._open(True)) as c,c:
                c.execute('BEGIN IMMEDIATE')
                yield c
        except sqlite3.IntegrityError:
            raise conflict() from None
        except (sqlite3.Error,OSError):
            raise unavailable() from None

    def separate(self,config):
        fields=('db',) if config['engine']=='sqlite' else ('wire_jar','driver_jar')
        if 'java_executable' in config:
            fields=(*fields,'java_executable')
        files=[Path(config[field]) for field in fields]
        for path in files:
            if _same_file(path,self.path):
                raise invalid()
        if 'audit_db' in config:
            audit=Path(config['audit_db'])
            for path in (self.path,*files):
                if _same_file(audit,path):
                    raise invalid()

    def _record(self,row):
        pid,revision,name,raw=row
        if type(revision) is not int or not 1<=revision<=2147483647 or not isinstance(raw,str):
            raise unavailable()
        try:
            config=validate_config(decode(raw.encode('utf-8'),MAX_CONFIG))
            if config['name']!=name:
                raise unavailable()
            return Profile(_uuid(pid),revision,config)
        except (ValueError,UnicodeError,NaviError):
            raise unavailable() from None

    def list(self):
        try:
            with closing(self._open(False)) as c:
                rows=c.execute("""SELECT profile_id,revision,name,config_json FROM studio_profiles
                    ORDER BY name COLLATE NOCASE,profile_id LIMIT ?""",(MAX_PROFILES+1,)).fetchall()
            if len(rows)>MAX_PROFILES:
                raise unavailable()
            return tuple(self._record(row) for row in rows)
        except (sqlite3.Error,OSError):
            raise unavailable() from None

    def current(self,profile):
        if not isinstance(profile,Profile):
            raise invalid()
        found=next((p for p in self.list() if p.profile_id==profile.profile_id),None)
        if found is None or found.revision!=profile.revision or found.config!=profile.config:
            raise conflict()
        return found

    def save(self,config,profile=None):
        config=validate_config(config)
        self.separate(config)
        raw=encode(config,MAX_CONFIG).decode('ascii')
        with self._transaction() as c:
            if profile is None:
                if c.execute('SELECT count(*) FROM studio_profiles').fetchone()[0]>=MAX_PROFILES:
                    raise NaviError('RESULT_LIMIT','Profile store is full')
                pid,revision=str(uuid4()),1
                c.execute('INSERT INTO studio_profiles VALUES(?,?,?,?)',(pid,revision,config['name'],raw))
            else:
                if not isinstance(profile,Profile) or type(profile.revision) is not int:
                    raise invalid()
                pid,revision=_uuid(profile.profile_id),profile.revision+1
                cur=c.execute("""UPDATE studio_profiles SET revision=?,name=?,config_json=?
                    WHERE profile_id=? AND revision=?""",(revision,config['name'],raw,pid,profile.revision))
                if cur.rowcount!=1:
                    raise conflict()
        return Profile(pid,revision,config)

    def delete(self,profile):
        if not isinstance(profile,Profile) or type(profile.revision) is not int:
            raise invalid()
        with self._transaction() as c:
            cur=c.execute('DELETE FROM studio_profiles WHERE profile_id=? AND revision=?',
                          (_uuid(profile.profile_id),profile.revision))
            if cur.rowcount!=1:
                raise conflict()


def probe_profile(store,profile,password=None,*,enable_explain=False):
    """Open a separate read session and actually discover visible objects.

    Password lives in memory for that session only. No ambient DBNAVI source
    settings are used by the managed JDBC connection.
    """
    if type(enable_explain) is not bool:
        raise invalid()
    config=store.current(profile).config
    store.separate(config)
    java='java'
    if 'java_executable' in config:
        java_path=Path(config['java_executable']).resolve(strict=True)
        if (not java_path.is_file() or
                (os.name=='nt' and java_path.suffix.lower()!='.exe') or
                (os.name!='nt' and not os.access(java_path,os.X_OK))):
            raise unavailable()
        java=str(java_path)
    # Validate the selected existing audit file before any source work. Never
    # create it here or fall back to an unaudited session when validation fails.
    audit=AuditStore(config['audit_db']) if 'audit_db' in config else None
    if config['engine']=='sqlite':
        if password is not None:
            raise invalid()
        source=Path(config['db']).resolve(strict=True)
        if not source.is_file():
            raise unavailable()
        service=Service(SQLiteAdapter(source,config['allow_tables'],relational_read=enable_explain))
    else:
        if not isinstance(password,str) or not 1<=len(password)<=4096 or '\x00' in password:
            raise invalid()
        read_config={'DBNAVI_JDBC_URL':config['jdbc_url'],'DBNAVI_DB_USER':config['user'],
                     'DBNAVI_DB_PASSWORD':password,'DBNAVI_DB_SCHEMA':config['schema'],
                     'DBNAVI_ALLOWED_TABLES':','.join(config['allow_tables'])}
        if enable_explain:
            read_config['DBNAVI_RELATIONAL_READ']='1'
        service=JdbcService(config['wire_jar'],config['driver_jar'],java=java,read_config=read_config)
    if audit is not None:
        service=AuditedService(service,audit,'cli')
    protected=(store.path,*(config[key] for key in ('db','audit_db','wire_jar','driver_jar','java_executable') if key in config))
    client=StudioClient(service,protected_paths=protected)
    dialect,objects=client.refresh()
    expected='sqlite' if config['engine']=='sqlite' else 'postgresql'
    if dialect!=expected:
        raise unavailable()
    store.current(profile)
    return client
