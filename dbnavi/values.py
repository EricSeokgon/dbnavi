"""Independent reference codec for trusted PostgreSQL built-in textual results.

Not a SQLite type inference layer. JSON text must already have been validated by
the database; it remains opaque here to preserve precision and duplicate keys.
"""
from datetime import date, time
from decimal import Decimal
import re
from .core import MAX_RESULT_BYTES, NaviError

PROFILE = 'canonical-values/0.1-draft'
TYPES = frozenset(('numeric','date','time','timestamp','timestamptz','json','jsonb'))
DECIMAL = re.compile(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?')
DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
TIME = re.compile(r'[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?')

def invalid():
    return NaviError('QUERY_FAILED','Value cannot be represented by the canonical value profile')

def _date(text):
    if not DATE.fullmatch(text):
        raise invalid()
    return date.fromisoformat(text).isoformat()

def _time(text):
    if not TIME.fullmatch(text):
        raise invalid()
    return time.fromisoformat(text).isoformat(timespec='microseconds')

def _timestamp(text, utc):
    if utc:
        for suffix in ('+00:00','+0000','+00','Z'):
            if text.endswith(suffix):
                text = text[:-len(suffix)]
                break
        else:
            raise invalid()
    if len(text) < 12 or text[10] not in ' T':
        raise invalid()
    return _date(text[:10])+'T'+_time(text[11:])+('Z' if utc else '')

def encode_native_text(native_type, text):
    if native_type not in TYPES:
        raise invalid()
    if text is None:
        return None
    if not isinstance(text, str):
        raise invalid()
    try:
        if len(text.encode('utf-8')) > MAX_RESULT_BYTES:
            raise NaviError('RESULT_LIMIT','Canonical value exceeds size limit')
        if native_type == 'numeric':
            if not DECIMAL.fullmatch(text):
                raise invalid()
            if len(text.lstrip('-').replace('.','')) > 1024:
                raise NaviError('RESULT_LIMIT','Decimal exceeds digit limit')
            n = Decimal(text)
            # Normalize signed zero without changing scale or applying a context.
            if n.is_zero():
                n = n.copy_abs()
            return {'type':'decimal','value':format(n,'f'),'scale':len(text.partition('.')[2])}
        if native_type == 'date':
            return {'type':'date','value':_date(text)}
        if native_type == 'time':
            return {'type':'time','value':_time(text)}
        if native_type == 'timestamp':
            return {'type':'timestamp','value':_timestamp(text,False)}
        if native_type == 'timestamptz':
            return {'type':'timestamp_with_timezone','value':_timestamp(text,True)}
        return {'type':'json','format':native_type,'value':text}
    except (ValueError, UnicodeError):
        raise invalid() from None
