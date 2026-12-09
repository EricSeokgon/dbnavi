"""Separate local synthetic change workspace controller.

Never exposed through the normal Studio read client, model tools, or wire/MCP.
The operator owns the policies, source and files. No independent authentication.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import uuid4

from .change_agent import ChangeAgent
from .change_review import ChangeReviewService, _detached, _static, reference
from .core import VERSION, NaviError
from .llm import LocalChatModel
from . import sqlite_apply, postgres_apply
from .wire import encode, decode, ERROR_CODES

MAX_DRAFT=65536


def denied():
    return NaviError('SQL_DENIED','Synthetic Studio change operation denied')


def _copy(value):
    return decode(encode(value,MAX_DRAFT),MAX_DRAFT)


def _json(value):
    return json.dumps(value,ensure_ascii=True,indent=2)


class StudioChange:
    """One reviewed amount-update candidate and one saved registered draft."""
    def __init__(self,review,policy,path=None,*,enabled=False,model_factory=None):
        if type(review) is not ChangeReviewService or type(policy) not in (
                sqlite_apply.SandboxPolicy,postgres_apply.PostgresSandboxPolicy):
            raise denied()
        if review.key!=policy.key or review.binding!=policy.bind(path):
            raise denied()
        self.review=review
        self.policy=policy
        self.path=Path(path).resolve(strict=True) if path is not None else None
        self.enabled=enabled is True
        self.model_factory=model_factory or LocalChatModel
        self.sqlite=type(policy) is sqlite_apply.SandboxPolicy
        self.target=[policy.key,None,'main','table','write_items'] if self.sqlite else [
            policy.key,'dbnavi_test','dbnavi_write_demo','table','write_items']
        columns=review.planner.policy.rules.get(tuple(self.target),())
        if 'amount' not in columns or (self.sqlite and 'amount' not in policy.columns):
            raise denied()
        self.clear()

    def clear(self):
        self._request=None
        self._planned=None
        self.candidate_text=''
        self.draft=None
        self.saved_path=None
        self.report=None

    def _binding(self):
        if self.policy.bind(self.path)!=self.review.binding:
            raise denied()

    def _call(self,method,params,*,planner=False):
        service=self.review.planner if planner else self.review
        req={'version':VERSION,'request_id':str(uuid4()),'method':method,'params':params}
        r=service.call(req)
        if not isinstance(r,dict) or r.get('request_id')!=req['request_id'] or r.get('version')!=VERSION:
            raise NaviError('SOURCE_UNAVAILABLE','Unexpected change response')
        if r.get('ok') is not True:
            err=r.get('error')
            code=err.get('code') if isinstance(err,dict) else None
            raise NaviError(code if isinstance(code,str) and code in ERROR_CODES else 'SOURCE_UNAVAILABLE',
                            'Change operation could not be verified')
        return _copy(r)

    def _check(self,draft):
        p=draft['plan']
        if (p['target_id']!=self.target or p['operation']!='update' or p['max_rows']!=1
                or len(p['keys'])!=1 or len(p['changes'])!=1
                or p['keys'][0]['column']!='id' or p['changes'][0]['column']!='amount'
                or any(v['type']!='int64' for v in (p['keys'][0]['value'],
                    p['changes'][0]['expected_old'],p['changes'][0]['new_value']))):
            raise denied()
        if self.sqlite:
            sqlite_apply._check_plan(p,self.policy,{'write_items'})
        else:
            postgres_apply._check_plan(p,self.policy)

    def _candidate(self,params,question=None):
        self._binding()
        draft=_detached(self._call('change.plan',params,planner=True)['result'])
        self._check(draft)
        self._binding()
        self._planned=encode(_static(draft['plan']),MAX_DRAFT)
        self._request=encode(params,MAX_DRAFT)
        # Display exact typed values and fingerprints before any registration.
        self.candidate_text=_json({'question':question,'unregistered':True,'params':params,
                                  'validated_plan_scope':_static(draft['plan'])})
        return 'proposed'

    def manual(self,key,old,new):
        self.clear()
        if any(not isinstance(v,str) or len(v)>20 for v in (key,old,new)):
            raise denied()
        typed=lambda v:{'type':'int64','value':v}
        return self._candidate({'operation':'update','target_id':self.target,
            'keys':{'id':typed(key)},'expected_old':{'amount':typed(old)},
            'new_values':{'amount':typed(new)},'max_rows':1})

    def propose(self,question,endpoint,model,*,consent=False):
        self.clear()
        if consent is not True:
            raise NaviError('INVALID_ARGUMENT','Explicit model transfer consent required')
        self._binding()
        agent=ChangeAgent(self.review.planner,self.policy,self.model_factory(endpoint,model),self.path)
        result=agent.propose(question,allow_metadata_to_model=True)
        if result['status']=='clarification_required':
            self.candidate_text=_json({'question':question,'status':'clarification_required',
                                      'message':result['message']})
            return 'clarification_required'
        return self._candidate(result['request']['params'],question)

    def register(self,shown,path,*,confirmed=False):
        if confirmed is not True or self._request is None or shown!=self.candidate_text:
            raise denied()
        self._binding()
        params=decode(self._request,MAX_DRAFT)
        current=_detached(self._call('change.plan',params,planner=True)['result'])
        self._check(current)
        if encode(_static(current['plan']),MAX_DRAFT)!=self._planned:
            raise denied()
        # Consume the candidate before registration. No implicit retries.
        expected=self._planned
        self._request=None
        self._planned=None
        self.candidate_text=''
        path=Path(path).absolute()
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,'wb') as out:
                saved=self._call('change.plan',params)
                draft=_detached(saved['result'])
                self._check(draft)
                if encode(_static(draft['plan']),MAX_DRAFT)!=expected:
                    raise denied()
                out.write(encode(saved,MAX_DRAFT))
                out.flush()
                os.fsync(out.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        self.draft=encode(draft,MAX_DRAFT)
        self.saved_path=path.resolve(strict=True)
        return self.refresh()

    def _read_file(self,path):
        with Path(path).open('rb') as fh:
            saved=decode(fh.read(MAX_DRAFT+1),MAX_DRAFT)
        if (not isinstance(saved,dict) or saved.get('ok') is not True
                or saved.get('version')!=VERSION or not isinstance(saved.get('request_id'),str)
                or set(saved)!={'version','request_id','ok','result'}):
            raise NaviError('INVALID_ARGUMENT','Expected a saved original change.plan response')
        draft=_detached(saved['result'])
        self._check(draft)
        return draft

    def load(self,path):
        self.clear()
        self._binding()
        path=Path(path).resolve(strict=True)
        draft=self._read_file(path)
        # A recomputed detached draft is not enough: lookup must match the
        # original registered digest and bound source/policies.
        self._apply_status(draft)
        self.draft=encode(draft,MAX_DRAFT)
        self.saved_path=path
        return self.refresh()

    def _saved(self):
        if self.draft is None or self.saved_path is None:
            raise denied()
        d=self._read_file(self.saved_path)
        if encode(d,MAX_DRAFT)!=self.draft:
            raise denied()
        return d

    def _apply_status(self,d):
        return (sqlite_apply.apply_status(self.review,d,self.policy,self.path) if self.sqlite
                else postgres_apply.apply_status(self.review,d,self.policy))

    def _report(self,d,review_status=None,action=None):
        review_status=review_status if review_status is not None else self._call('change.status',reference(d))['result']
        status=self._apply_status(d)
        self.report={'draft':d,'review':review_status,'apply':status,'last_action':action}
        return _copy(self.report)

    def refresh(self):
        self.report=None
        self._binding()
        return self._report(self._saved())

    def preview(self):
        self.report=None
        self._binding()
        d=self._saved()
        r=self._call('change.preview',{'draft':d})['result']
        return self._report(d,r)

    def request_approval(self):
        self.report=None
        self._binding()
        d=self._saved()
        r=self._call('change.request_approval',reference(d))['result']
        return self._report(d,r)

    def decide(self,decide):
        self.report=None
        self._binding()
        d=self._saved()
        def checked(text):
            answer=decide(text)
            # The original persisted draft must still exist after the dialog.
            self._saved()
            self._binding()
            return answer
        r=self.review.review_with_decision(d,checked)
        return self._report(d,r)

    def apply(self,confirm):
        self.report=None
        if not self.enabled:
            raise denied()
        self._binding()
        d=self._saved()
        def checked(text):
            answer=confirm(text)
            self._saved()
            return answer
        result=(sqlite_apply.apply_with_confirmation(self.review,d,self.policy,self.path,
                    {'write_items'},checked,enabled=True) if self.sqlite else
                postgres_apply.apply_with_confirmation(self.review,d,self.policy,checked,enabled=True))
        # Return the observed action even if the subsequent status lookup
        # fails: the original commit might already have succeeded.
        self.report={'draft':d,'review':None,'apply':result,'last_action':result}
        return _copy(self.report)

    def reconcile(self):
        self.report=None
        self._binding()
        d=self._saved()
        result=(sqlite_apply.reconcile_change(self.review,d,self.policy,self.path) if self.sqlite
                else postgres_apply.reconcile_change(self.review,d,self.policy))
        self.report={'draft':d,'review':None,'apply':result['status'],'last_action':result}
        return _copy(self.report)

    def history(self,limit=100):
        """Read stored session-bound history only; never inspect the live source."""
        from .studio_history import validate_change_history
        return validate_change_history(self.review.store.bound_write_history(
            self.review.key,self.review.binding,limit),limit)

    def recover_history(self,selected_event,original_draft_path):
        """Explicit original-draft receipt check, isolated from the active workspace.

        The existing reconciliation can update only the local registry; it never
        retries a source write. A selected row supplies identity, not authority.
        """
        from .studio_history import validate_change_event,validate_recovery
        selected=validate_change_event(selected_event)
        if selected['source_key']!=self.review.key:raise denied()
        other=StudioChange(self.review,self.policy,self.path,enabled=False)
        path=Path(original_draft_path).resolve(strict=True)
        draft=other._read_file(path)
        if reference(draft)!={'plan_id':selected['plan_id'],'plan_digest':selected['plan_digest']}:
            raise denied()
        # _saved() rereads and compares exact bytes before reconciliation. Do
        # not load or replace the active plan, even if the file check fails.
        other.draft=encode(draft,MAX_DRAFT)
        other.saved_path=path
        result=other.reconcile()['last_action']
        return validate_recovery(result,selected,self.sqlite)
