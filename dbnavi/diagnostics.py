"""Local diagnostic helpers. No SQL execution, tuning DDL or model calls here."""
from __future__ import annotations
import math
import re
from .core import NaviError
from .wire import encode, ERROR_CODES
from .audit import OPERATIONS, TERMINAL, MAX_HISTORY

PROFILE='query-diagnostics/0.1-draft'
ERROR_HINTS={
    'INVALID_ARGUMENT':('request_validation','Check request fields, types and configured limits.'),
    'VERSION_UNSUPPORTED':('compatibility','Use a supported interface version.'),
    'METHOD_UNSUPPORTED':('capability','Discover enabled profiles before choosing an operation.'),
    'OBJECT_NOT_FOUND':('access_or_visibility','Ask the operator to verify current object visibility; do not bypass policy.'),
    'SQL_DENIED':('policy_denied','Review the supported read policy; do not retry or bypass it.'),
    'QUERY_TIMEOUT':('timeout','Inspect workload, lock waits and supported execution plans before retrying.'),
    'QUERY_FAILED':('query_failure','Check current metadata, supported types and query shape; root cause is not known.'),
    'RESULT_LIMIT':('result_limit','Narrow the authorized result scope or reduce requested output.'),
    'SOURCE_UNAVAILABLE':('source_or_audit_unavailable','Verify source connectivity, configuration and audit storage; execution outcome may be unknown.')
}

def classify_error(code):
    if not isinstance(code,str) or code not in ERROR_CODES:
        raise NaviError('INVALID_ARGUMENT','Unknown standard error code')
    category,hint=ERROR_HINTS[code]
    return {'profile':PROFILE,'error_code':code,'category':category,'hint':hint,
            'one_shot_replan_candidate':code=='QUERY_FAILED','automatic_retry':False}


def analyze_explain(result):
    """Recognize a small set of native plan node labels without echoing raw text."""
    if (not isinstance(result,dict) or result.get('profile')!='query-explain/0.1-draft'
            or result.get('analyze') is not False or result.get('execution_performed') is not False):
        raise NaviError('INVALID_ARGUMENT','Expected a non-executing explain result')
    dialect=result.get('dialect')
    fmt={'sqlite':'sqlite_query_plan','postgresql':'postgresql_explain_text'}.get(dialect) if isinstance(dialect,str) else None
    rows=result.get('rows')
    truncated=result.get('truncated')
    if (fmt is None or result.get('plan_format')!=fmt or not isinstance(rows,list) or len(rows)>200
            or type(truncated) is not bool or type(result.get('row_count')) is not int
            or result['row_count']!=len(rows)):
        raise NaviError('INVALID_ARGUMENT','Invalid explain result shape')
    try:
        encode(result,262144+16384)
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise NaviError('RESULT_LIMIT','Explain input exceeds diagnostic budget') from None
    counts={k:0 for k in ('scan','index_access','sort_or_temp','join','aggregate','other')}
    for row in rows:
        if (not isinstance(row,list) or len(row)!=(4 if dialect=='sqlite' else 1)
                or not isinstance(row[-1],str)
                or (dialect=='sqlite' and any(type(v) is not int for v in row[:3]))):
            raise NaviError('INVALID_ARGUMENT','Invalid native plan row')
        line=row[-1].strip()
        # Never return line content, identifiers, predicate literals or raw cost strings.
        if dialect=='sqlite':
            if line.startswith(('SCAN ','SEARCH ')) and re.search(r'\bUSING (?:COVERING |AUTOMATIC (?:PARTIAL )?COVERING )?INDEX\b|\bUSING INTEGER PRIMARY KEY\b|\bUSING PRIMARY KEY\b',line):
                kind='index_access'
            elif line.startswith('SCAN '):
                kind='scan'
            elif line.startswith('USE TEMP B-TREE'):
                kind='sort_or_temp'
            else:
                kind='other'
        else:
            # Match node labels at the start, not filters, arbitrary text or costs.
            line=re.sub(r'^->\s*','',line)
            if re.match(r'^(?:Parallel )?Seq Scan\b',line):
                kind='scan'
            elif re.match(r'^(?:Parallel )?(?:Index(?: Only)? Scan|Bitmap (?:Heap|Index) Scan)\b',line):
                kind='index_access'
            elif re.match(r'^(?:Incremental )?Sort\b',line):
                kind='sort_or_temp'
            elif re.match(r'^(?:Parallel )?(?:Nested Loop|Hash Join|Merge Join|Hash (?:Left|Right|Full|Semi|Anti) Join|Merge (?:Left|Right|Full|Semi|Anti) Join)\b',line):
                kind='join'
            elif re.match(r'^(?:(?:Partial|Finalize) )?(?:HashAggregate|GroupAggregate|Aggregate|Group)\b',line):
                kind='aggregate'
            else:
                kind='other'
        counts[kind]+=1
    hints=[]
    if counts['scan']:
        hints.append({'code':'SCAN_REVIEW','message':'Review selectivity, table size and existing predicate/join indexes. A scan may be optimal for a small table or broad query.'})
    if counts['sort_or_temp']:
        hints.append({'code':'SORT_REVIEW','message':'Review GROUP BY and ORDER BY, output bounds and existing indexes; sort cost is not measured runtime.'})
    if counts['join']:
        hints.append({'code':'JOIN_REVIEW','message':'Review declared key cardinality, selectivity and statistics; the join label alone does not prove a bottleneck.'})
    if counts['aggregate']:
        hints.append({'code':'AGGREGATE_REVIEW','message':'Review grouping cardinality and aggregate input size.'})
    if truncated:
        hints.append({'code':'PARTIAL_PLAN','message':'Plan output is truncated; the analysis covers returned lines only.'})
    return {'profile':PROFILE,'dialect':dialect,'analysis_kind':'heuristic_node_labels',
            'plan_lines':len(rows),'truncated':truncated,'node_counts':counts,'hints':hints,
            'actual_runtime_measured':False,'index_creation_performed':False}


def history_stats(history):
    """Compute statistics over the bounded returned audit window, not all history."""
    if not isinstance(history,dict) or history.get('profile')!='local-audit/0.1-draft':
        raise NaviError('INVALID_ARGUMENT','Expected local audit history')
    events=history.get('events')
    if not isinstance(events,list) or len(events)>MAX_HISTORY:
        raise NaviError('INVALID_ARGUMENT','Invalid history window')
    status_counts={s:0 for s in sorted(TERMINAL|{'started'})}
    operations={op:0 for op in sorted(OPERATIONS)}
    timings=[]
    successful=[]
    for e in events:
        if not isinstance(e,dict):
            raise NaviError('INVALID_ARGUMENT','Invalid history event')
        status,op,elapsed=e.get('status'),e.get('operation'),e.get('elapsed_ms')
        if (not isinstance(status,str) or status not in status_counts or
                not isinstance(op,str) or op not in operations or
                (elapsed is not None and (type(elapsed) is not int or not 0<=elapsed<2**63))):
            raise NaviError('INVALID_ARGUMENT','Invalid history classification')
        status_counts[status]+=1
        operations[op]+=1
        if status in ('succeeded','failed','denied') and elapsed is not None:
            timings.append(elapsed)
            if status=='succeeded':
                successful.append(elapsed)
    def latency(values):
        if not values:
            return {'sample_count':0,'mean_ms':None,'p95_ms':None,'max_ms':None}
        values=sorted(values)
        return {'sample_count':len(values),'mean_ms':round(sum(values)/len(values),2),
                'p95_ms':values[math.ceil(.95*len(values))-1],'max_ms':values[-1]}
    denominator=sum(status_counts[s] for s in ('succeeded','failed','denied'))
    return {'profile':PROFILE,'scope':'latest_returned_audit_window','event_count':len(events),
            'status_counts':status_counts,'operation_counts':operations,
            'completed_classified_attempts':denominator,
            'success_rate_percent':round(status_counts['succeeded']*100/denominator,2) if denominator else None,
            'classified_attempt_latency':latency(timings),'successful_latency':latency(successful),
            'latency_kind':'host_elapsed_ms'}


def repair_eligible(prior):
    """Only an actual, reviewed dispatch reporting QUERY_FAILED is eligible."""
    if not isinstance(prior,dict) or prior.get('status')!='execution_failed' or prior.get('executed') is not True:
        return False
    response=prior.get('response')
    proposal=prior.get('proposal')
    if not isinstance(response,dict) or response.get('ok') is not False or not isinstance(proposal,dict):
        return False
    request=proposal.get('request')
    err=response.get('error')
    return (proposal.get('status')=='proposed' and isinstance(request,dict)
            and request.get('method') in ('query.read','query.relational')
            and isinstance(err,dict) and err.get('code')=='QUERY_FAILED'
            and isinstance(request.get('request_id'),str)
            and response.get('request_id')==request['request_id']
            and isinstance(request.get('params'),dict))


def repair_once(agent,prior,question,tables,input_stream,output_stream,*,allow_metadata_to_model=False):
    """One explicitly requested new proposal; never dispatch without a second review."""
    if not repair_eligible(prior):
        return prior
    if not input_stream.isatty() or allow_metadata_to_model is not True:
        raise NaviError('INVALID_ARGUMENT','Interactive review and metadata authorization required for repair')
    output_stream.write('The read failed. Type REPLAN for one new proposal (no automatic execution): ')
    output_stream.flush()
    if input_stream.readline(32).rstrip('\r\n')!='REPLAN':
        return prior
    from .agent import review_execute
    old=prior['proposal']['request']
    params=old['params']
    try:
        new=agent.replan(question,tables,params['max_rows'],params['timeout_ms'],
                         allow_metadata_to_model=True)
    except NaviError as exc:
        code=exc.code if exc.code in ERROR_CODES else 'QUERY_FAILED'
        return {**prior,'repair':{'status':'proposal_failed','error_code':code,'attempts':1}}
    if new.get('status')!='proposed':
        return {**prior,'repair':{'status':'clarification_required','attempts':1,'proposal':new}}
    new_req=new['request']
    if new_req['method']==old['method'] and new_req['params']==old['params']:
        return {**prior,'repair':{'status':'unchanged','attempts':1}}
    second=review_execute(agent.service,new,input_stream,output_stream)
    # Do not include the original backend response or its raw error message in
    # the repair result. Neither response is sent back to the model.
    return {**second,'repair':{'status':'reviewed_new_proposal','attempts':1,'previous_error_code':'QUERY_FAILED'}}
