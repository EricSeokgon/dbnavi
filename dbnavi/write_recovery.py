"""Atomic synthetic transaction evidence and conservative local reconciliation."""
from __future__ import annotations
from .core import NaviError

PROFILE='write-recovery/0.1-draft'
FIELDS=('plan_id','attempt_id','plan_digest','source_binding','write_policy_fingerprint')
RECEIPT_TABLE='dbnavi_write_receipts'
RECEIPT_SELECT=(
    'SELECT CASE WHEN plan_id=? AND attempt_id=? AND plan_digest=? '
    'AND source_binding=? AND write_policy_fingerprint=? THEN 1 ELSE 0 END '
    'FROM main.dbnavi_write_receipts WHERE plan_id=? OR attempt_id=? LIMIT 2'
)


def expected_receipt(ref,attempt,binding):
    from .change_review import _id,_hex
    return dict(zip(FIELDS,(_id(ref['plan_id']),_id(attempt),
                            _hex(ref['plan_digest']),_hex(binding[0]),_hex(binding[1]))))


def receipt_args(receipt):
    return tuple(receipt[k] for k in FIELDS)


def evidence_from_flags(flags):
    if not flags:
        return 'ABSENT'
    return 'MATCHED' if flags==[(1,)] else 'MISMATCH'


def reconcile(review,draft,status,check):
    """Read source evidence; only the local registry can be reconciled.

    Never infer rollback from missing evidence or current business values.
    No source mutation, approval renewal or automatic retry.
    """
    from .change_review import _detached,reference
    draft=_detached(draft)
    current=status(draft)
    attempt=current['attempt_id']
    evidence='NOT_ATTEMPTED'
    reconciled=False
    if attempt is not None:
        receipt=expected_receipt(reference(draft),attempt,review.binding)
        evidence=check(receipt)
        if evidence not in ('MATCHED','ABSENT','MISMATCH'):
            raise NaviError('SOURCE_UNAVAILABLE','Source receipt could not be verified')
        if evidence=='MATCHED' and current['apply_state'] in ('APPLYING','COMMIT_UNKNOWN'):
            reconciled=review.store.reconcile_apply(reference(draft),review.key,
                                                     review.policy,review.binding,attempt)
            current=status(draft)
        if evidence=='MATCHED' and current['apply_state']=='ROLLED_BACK':
            evidence='CONFLICT'
        if current['attempt_id']!=attempt:
            raise NaviError('SOURCE_UNAVAILABLE','Local attempt changed during reconciliation')
    return {'profile':PROFILE,'evidence':evidence,'reconciled':reconciled,
            'status':current,'source_write_performed':False,'retry_permitted':False}
