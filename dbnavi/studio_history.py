"""Bounded, privacy-minimized local history presentation for Studio.

No source dispatch, replay, model call, export, or approval authority. Stored
metadata is validated before it reaches the UI, even in operator-owned files.
"""
from __future__ import annotations

from datetime import datetime
import re
from uuid import UUID

from .audit import AuditStore, AuditedService, MAX_HISTORY, OPERATIONS, TRANSPORTS, REVIEWS, TERMINAL
from .core import NaviError, bounded_int
from .diagnostics import history_stats
from .studio_client import StudioClient
from .wire import decode, encode, ERROR_CODES

MAX_REPORT_BYTES=131072
QUERY_SCOPE='configured_local_audit_file_latest_events_not_source_scoped'
CHANGE_SCOPE='configured_session_source_binding_and_write_policy_latest_created'
QUERY_EVENT_FIELDS=('seq','event_id','operation','transport','review','started_at',
                    'finished_at','status','elapsed_ms','output_count','truncated','error_code')
CHANGE_EVENT_FIELDS=('plan_id','source_key','plan_digest','review_state','created_at','expires_at',
                     'verified_at','requested_at','decided_at','apply_state','attempt_id',
                     'started_at','finished_at','outcome_code')
APPLY_STATUS_FIELDS=('profile','plan_id','plan_digest','review_state','apply_state','attempt_id',
                     'started_at','finished_at','outcome_code','retry_permitted','sandbox_only','affected_rows')
REVIEW_STATES=frozenset(('DRAFT','PREVIEWED','APPROVAL_PENDING','APPROVED','REJECTED','EXPIRED','STALE'))
APPLY_STATES=frozenset(('READY','APPLYING','APPLIED','ROLLED_BACK','COMMIT_UNKNOWN'))
OUTCOMES=frozenset(('COMMITTED','STALE_OR_DENIED','CONSTRAINT_OR_QUERY_FAILED','COMMIT_UNKNOWN','RECONCILED_COMMIT'))
STAMP=re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z')
HEX=re.compile(r'[0-9a-f]{64}')


def unavailable():
    return NaviError('SOURCE_UNAVAILABLE','Local history metadata could not be verified')


def detached(value):
    try:
        return decode(encode(value,MAX_REPORT_BYTES),MAX_REPORT_BYTES)
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise unavailable() from None


def fields(value,names):
    if not isinstance(value,dict) or set(value)!=set(names):
        raise unavailable()


def enum(value,choices,nullable=False):
    if value is None and nullable:return
    if not isinstance(value,str) or value not in choices:raise unavailable()


def integer(value,low=0,high=2**63-1,nullable=False):
    if value is None and nullable:return
    if type(value) is not int or not low<=value<=high:raise unavailable()


def uuid(value,nullable=False):
    if value is None and nullable:return
    try:
        if not isinstance(value,str) or len(value)!=36:raise ValueError()
        parsed=UUID(value)
        if not parsed.int or str(parsed)!=value:raise ValueError()
    except ValueError:
        raise unavailable() from None


def stamp(value,nullable=False):
    if value is None and nullable:return
    try:
        if not isinstance(value,str) or not STAMP.fullmatch(value):raise ValueError()
        datetime.fromisoformat(value)
    except ValueError:
        raise unavailable() from None


def digest(value):
    if not isinstance(value,str) or not HEX.fullmatch(value):raise unavailable()


def validate_query_history(value,limit=MAX_HISTORY):
    limit=bounded_int(limit,'limit',1,MAX_HISTORY)
    value=detached(value)
    fields(value,('profile','events'))
    events=value['events']
    if value['profile']!='local-audit/0.1-draft' or not isinstance(events,list) or len(events)>limit:
        raise unavailable()
    previous=2**63
    ids=set()
    for e in events:
        fields(e,QUERY_EVENT_FIELDS)
        integer(e['seq'],1)
        uuid(e['event_id'])
        if e['seq']>=previous or e['event_id'] in ids:raise unavailable()
        previous=e['seq'];ids.add(e['event_id'])
        enum(e['operation'],OPERATIONS);enum(e['transport'],TRANSPORTS);enum(e['review'],REVIEWS)
        enum(e['status'],TERMINAL|{'started'})
        stamp(e['started_at']);stamp(e['finished_at'],True)
        integer(e['elapsed_ms'],nullable=True);integer(e['output_count'],high=1000,nullable=True)
        if e['truncated'] is not None and type(e['truncated']) is not bool:raise unavailable()
        enum(e['error_code'],ERROR_CODES,True)
        if e['status']=='started':
            if any(e[k] is not None for k in ('finished_at','elapsed_ms','output_count','truncated','error_code')):
                raise unavailable()
        elif e['finished_at'] is None or e['elapsed_ms'] is None:
            raise unavailable()
    return {'profile':'studio-query-history/0.1-draft','scope':QUERY_SCOPE,
            'state_freshness':'stored_not_revalidated','events':events,'statistics':history_stats(value)}


def validate_change_event(value):
    value=detached(value)
    fields(value,CHANGE_EVENT_FIELDS)
    uuid(value['plan_id']);uuid(value['source_key']);digest(value['plan_digest'])
    enum(value['review_state'],REVIEW_STATES)
    stamp(value['created_at']);stamp(value['expires_at'])
    for name in ('verified_at','requested_at','decided_at'):stamp(value[name],True)
    _apply_metadata(value)
    return value


def _apply_metadata(value):
    enum(value['apply_state'],APPLY_STATES)
    uuid(value['attempt_id'],True)
    stamp(value['started_at'],True);stamp(value['finished_at'],True)
    enum(value['outcome_code'],OUTCOMES,True)
    state=value['apply_state']
    if state=='READY':
        if any(value[k] is not None for k in ('attempt_id','started_at','finished_at','outcome_code')):
            raise unavailable()
    elif value['attempt_id'] is None or value['started_at'] is None:
        raise unavailable()
    elif state=='APPLYING':
        if value['finished_at'] is not None or value['outcome_code'] is not None:raise unavailable()
    elif value['finished_at'] is None or value['outcome_code'] is None:
        raise unavailable()
    allowed={'APPLIED':{'COMMITTED','RECONCILED_COMMIT'},
             'ROLLED_BACK':{'STALE_OR_DENIED','CONSTRAINT_OR_QUERY_FAILED'},
             'COMMIT_UNKNOWN':{'COMMIT_UNKNOWN'}}
    if state in allowed and value['outcome_code'] not in allowed[state]:raise unavailable()


def validate_change_history(value,limit=MAX_HISTORY):
    limit=bounded_int(limit,'limit',1,MAX_HISTORY)
    value=detached(value)
    fields(value,('profile','scope','state_freshness','events'))
    if (value['profile']!='write-history/0.1-draft' or value['scope']!='local_bound_plans_latest_created'
            or value['state_freshness']!='stored_not_revalidated' or not isinstance(value['events'],list)
            or len(value['events'])>limit):raise unavailable()
    events=[validate_change_event(e) for e in value['events']]
    if len({e['plan_id'] for e in events})!=len(events):raise unavailable()
    if events!=sorted(events,key=lambda e:(e['created_at'],e['plan_id']),reverse=True):raise unavailable()
    return {'profile':'studio-change-history/0.1-draft','scope':CHANGE_SCOPE,
            'state_freshness':'stored_not_revalidated','events':events}


def validate_recovery(value,selected,sqlite):
    """Do not expose a saved draft or unknown fields in a history action report."""
    value=detached(value)
    fields(value,('profile','evidence','reconciled','status','source_write_performed','retry_permitted'))
    if (value['profile']!='write-recovery/0.1-draft' or type(value['reconciled']) is not bool
            or value['source_write_performed'] is not False or value['retry_permitted'] is not False):
        raise unavailable()
    enum(value['evidence'],{'NOT_ATTEMPTED','MATCHED','ABSENT','MISMATCH','CONFLICT'})
    s=value['status']
    fields(s,APPLY_STATUS_FIELDS)
    if (s['profile']!=('sqlite-local-apply/0.1-draft' if sqlite else 'postgres-local-apply/0.1-draft')
            or s['plan_id']!=selected['plan_id'] or s['plan_digest']!=selected['plan_digest']
            or s['retry_permitted'] is not False or s['sandbox_only'] is not True):raise unavailable()
    enum(s['review_state'],REVIEW_STATES)
    _apply_metadata(s)
    integer(s['affected_rows'],high=1,nullable=True)
    if value['reconciled'] and (value['evidence']!='MATCHED' or s['apply_state']!='APPLIED'):
        raise unavailable()
    return value


class StudioHistory:
    def __init__(self,client):
        if not isinstance(client,StudioClient):raise ValueError('Expected Studio read client')
        self.client=client

    @property
    def enabled(self):
        return (self.client is not None and type(self.client.service) is AuditedService
                and type(self.client.service.store) is AuditStore)

    def history(self,limit=MAX_HISTORY):
        limit=bounded_int(limit,'limit',1,MAX_HISTORY)
        if not self.enabled:
            raise NaviError('METHOD_UNSUPPORTED','Configure a separate local audit file in the saved profile or direct Studio')
        return validate_query_history(self.client.service.store.history(limit),limit)
