"""Pure profile-form readiness and fixed connection-manager error guidance."""
from __future__ import annotations

from dataclasses import dataclass

from .core import NaviError
from .studio_profiles import ProfileConfigError, validate_config_syntax
from .wire import ERROR_CODES

_FIELDS=('name','engine','allow_tables','db','jdbc_url','user','schema','wire_jar',
         'driver_jar','java_executable','audit_db')
_HINTS={
    'name':'Enter a printable profile name of 1–80 characters.',
    'engine':'Choose SQLite or JDBC as the connection engine.',
    'allow_tables':('Enter 1–100 distinct lowercase table names separated by commas. '
                    'Start each name with a lowercase letter or underscore; use letters, digits and underscores. '
                    'sqlite_ names are reserved.'),
    'db':'Choose an absolute path for the SQLite file, using at most 4,096 printable characters.',
    'jdbc_url':('Use jdbc:postgresql://127.0.0.1:5432/database or localhost with '
                'a port from 1 to 65535 and a database name. URL options are not accepted.'),
    'user':'Enter a reader user of 1–63 letters, digits or underscores, beginning with a letter or underscore.',
    'schema':('Enter a lowercase schema name of 1–63 letters, digits or underscores. '
              'Start with a lowercase letter or underscore; pg_ schemas and information_schema are reserved.'),
    'wire_jar':'Choose an absolute path for the DBNavi wire JAR, using at most 4,096 printable characters.',
    'driver_jar':'Choose an absolute path for the PostgreSQL driver JAR, using at most 4,096 printable characters.',
    'java_executable':('Choose an absolute Java executable path of at most 4,096 printable characters, '
                       'or leave it blank to use Java on PATH.'),
    'audit_db':('Choose an absolute Audit DB path of at most 4,096 printable characters, '
                'or leave it blank.'),
}
_GENERAL_HINT='Check the connection fields and reduce settings that exceed the supported size.'


@dataclass(frozen=True)
class ProfileInput:
    """Immutable input result; every config access returns an independent dict."""
    _items: tuple | None
    field: str | None
    message: str

    @property
    def config(self):
        if self._items is None:
            return None
        return {key:list(value) if key=='allow_tables' else value for key,value in self._items}


def _rejected(field=None):
    field=field if isinstance(field,str) and field in _HINTS else None
    return ProfileInput(None,field,_HINTS.get(field,_GENERAL_HINT))


def profile_input(values):
    """Assemble active form fields and validate without filesystem or source I/O.

    Readiness is not a connection test. Unknown fields are rejected, inactive
    fields are omitted, and optional empty paths retain the legacy profile shape.
    """
    if not isinstance(values,dict) or any(key not in _FIELDS for key in values):
        return _rejected()
    draft={}
    for name in _FIELDS:
        value=values.get(name,'')
        if not isinstance(value,str):
            return _rejected(name)
        draft[name]=value.strip()
    config={'name':draft['name'],'engine':draft['engine'],
            'allow_tables':[value.strip() for value in draft['allow_tables'].split(',')]}
    if draft['audit_db']:
        config['audit_db']=draft['audit_db']
    if draft['engine']=='jdbc' and draft['java_executable']:
        config['java_executable']=draft['java_executable']
    fields=('db',) if draft['engine']=='sqlite' else ('jdbc_url','user','schema','wire_jar','driver_jar')
    config.update((name,draft[name]) for name in fields)
    try:
        valid=validate_config_syntax(config)
    except ProfileConfigError as exc:
        return _rejected(exc.field)
    except Exception:
        # Local validator failures must not surface paths or rejected values.
        return _rejected()
    items=tuple((key,tuple(value) if key=='allow_tables' else value) for key,value in valid.items())
    return ProfileInput(items,None,'')


def profile_error(exc,*,action,engine=None):
    """Return fixed operation guidance from an allowlisted code, never raw text."""
    code=exc.code if isinstance(exc,NaviError) else None
    code=code if isinstance(code,str) and code in ERROR_CODES else 'SOURCE_UNAVAILABLE'
    action=action if isinstance(action,str) and action in ('load','save','delete','connect') else None
    if action is None:
        return code+' — The profile operation could not be completed. Check the saved connection settings.'
    if code=='INVALID_ARGUMENT':
        message={
            'load':'Choose a valid existing Studio profile store.',
            'save':'Check the connection fields, then save the profile.',
            'delete':'Select a saved profile before deleting its settings.',
            'connect':'Check the saved connection fields before testing or opening.',
        }[action]
    elif code=='SQL_DENIED':
        if action=='connect':
            message=('The saved profile changed or the source does not meet the read-only policy. '
                     'Reload profiles and check the configured permissions.')
        elif action=='save':
            message='Saved settings changed or the name is already in use. Reload profiles before saving.'
        else:
            message='Profile access was denied or the saved settings changed. Reload profiles before continuing.'
    elif code=='SOURCE_UNAVAILABLE':
        if action=='connect' and engine=='jdbc':
            message=('Check the local PostgreSQL service, reader settings, Java and JAR files, '
                     'and optional Audit DB. Use Java executable to select an existing Java 21+ installation.')
        elif action=='connect' and engine=='sqlite':
            message='Check the SQLite file, its read permissions, and the optional Audit DB.'
        elif action=='connect':
            message='Check the saved source settings, required runtime files, and the optional Audit DB.'
        else:
            message='The profile store or a selected file could not be accessed. Check the store and file permissions.'
    elif code=='QUERY_TIMEOUT':
        message='The connection operation exceeded its time budget. Check the configured local source before trying again.'
    elif code=='VERSION_UNSUPPORTED':
        message='The configured source uses an incompatible interface version. Use matching DBNavi runtime components.'
    elif code=='METHOD_UNSUPPORTED':
        message='The configured source does not provide a required read operation.'
    elif code=='OBJECT_NOT_FOUND':
        message='A configured table is unavailable or not allowed. Check the schema and Allowed tables.'
    elif code=='QUERY_FAILED':
        message='The connection operation failed. Check source permissions and the saved connection settings.'
    else:  # RESULT_LIMIT is the only other allowlisted code.
        message=('Source metadata exceeds the Studio display budget. Reduce Allowed tables.' if action=='connect'
                 else 'The profile settings or saved profile count exceed the supported limit.')
    return code+' — '+message
