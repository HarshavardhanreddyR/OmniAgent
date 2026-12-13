"""Independent gold scorer: no imports of production checks or contracts.

Host execution events are trusted run records; the submitted decision is not.
Reconstruct actual opened observations, check event payloads against the host
fixture server, then independently join source rows and compare allowed answers.
"""
import copy
from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
import json
import math
import re
import statistics


def strict_equal(left,right):
    if type(left) is not type(right):return False
    if type(left) is dict:return left.keys()==right.keys() and all(strict_equal(left[k],right[k]) for k in left)
    if type(left) is list:return len(left)==len(right) and all(strict_equal(a,b) for a,b in zip(left,right))
    return left==right


def snapshot_hash(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def action_input(value):
    """Independent strict JSON argument semantics, including duplicate rejection."""
    def reject(token):raise ValueError('invalid numeric tool argument')
    def pairs(items):
        out={}
        for key,item in items:
            if key in out:raise ValueError('duplicate tool argument key')
            out[key]=item
        return out
    result=json.loads(value,object_pairs_hook=pairs,parse_float=reject,parse_constant=reject)
    if type(result) is not dict:raise ValueError('tool input must be an object')
    return result


def decimal_text(number):
    whole,remainder=divmod(number.numerator,number.denominator)
    digits=[]
    while remainder:
        digit,remainder=divmod(remainder*10,number.denominator);digits.append(str(digit))
        if len(digits)>128:raise ValueError('non-terminating or out-of-range normalized decimal')
    if len(str(whole))>128:raise ValueError('normalized integer out of range')
    return str(whole)+('.'+''.join(digits) if digits else '')


def validate_details(decision,data,sources):
    """Check the actual submitted citation template, independently of gold/PASS."""
    claims=decision['claims'];citations=decision['citations']
    if type(citations) is not list:raise ValueError('detailed citations must be an array')
    expected_ids=[eid for claim in claims for eid in claim['eids']]
    actual_ids=[c['eid'] for c in citations]
    if len(set(expected_ids))!=len(expected_ids) or len(set(actual_ids))!=len(actual_ids) or set(actual_ids)!=set(expected_ids):
        raise ValueError('unallowed source combination: detailed citation set does not match submitted claim references')
    evidence={e['eid']:e for e in data['evidence']}
    submitted={c['eid']:c for c in citations}
    for claim in claims:
        field=claim['field']
        if claim['transform_id']!=data['task']['validators'][field]:raise ValueError('changed claim transform')
        for eid in claim['eids']:
            e=evidence[eid];source=sources[e['receipt_id']]
            rows=[r for r in source['records'] if r['locator']==e['locator']]
            if len(rows)!=1:raise ValueError('detailed citation locator is not observed')
            row=rows[0];value,unit=normalized(row['field'],row['value'],row['unit'])
            value=decimal_text(value) if row['field']=='rate' and value is not None else value
            expected=dict(eid=eid,receipt_id=e['receipt_id'],artifact_sha256=snapshot_hash(source),
                          source_revision=source['source_revision'],locator=row['locator'],
                          group=[source['paper'],source['revision'],row['sample'],row['experiment']],
                          field=row['field'],raw=row['value'],raw_unit=row['unit'],normalized_value=value,
                          unit=unit,binding_ids=e['binding_ids'],extractor_version='structured_v1')
            if not strict_equal(submitted[eid],expected):raise ValueError('submitted detailed citation differs from actual opened source')
            if row['field']!=field or not strict_equal(value,claim['normalized_value']) or unit!=claim['unit']:
                raise ValueError('changed answer value or dimension relative to its detailed citation')


def normalized(field,value,unit):
    if value is None:
        return None,unit
    if field=='rate':
        scales={'umol/h':('umol/h',1),'mmol/h':('umol/h',1000),
                'umol/g/h':('umol/g/h',1),'mmol/g/h':('umol/g/h',1000)}
        if type(value) not in (str,int) or unit not in scales:
            raise ValueError('invalid number/unit')
        if type(value) is int and (value<0 or value.bit_length()>426):
            raise ValueError('integer out of scoring range')
        literal=str(value)
        if len(literal)>257 or re.fullmatch(r'(?:0|[1-9][0-9]{0,127})(?:\.[0-9]{1,128})?',literal) is None:
            raise ValueError('decimal out of independent scoring range')
        result=Fraction(literal)*scales[unit][1]
        return result,scales[unit][0]
    if field=='donor_added' and type(value) is not bool:
        raise ValueError('not a boolean')
    if field=='light' and (type(value) is not str or not value):
        raise ValueError('not text')
    if unit is not None:
        raise ValueError('unexpected unit')
    return value,None


def reconstruct(case,prediction):
    data,sources=copy.deepcopy(case['data']),copy.deepcopy(case['sources'])
    catalog={a.action_id:a for a in case['catalog']}
    calls=cost=0; pending=None; seen=set()
    events=prediction['events']
    if not events or events[0]['event']!='initial' or events[0]['candidate']!=data or events[0]['sources']!=sources:
        raise ValueError('missing/changed initial host observation')
    if any(e.get('seq')!=i for i,e in enumerate(events)) or events[-1]['event']!='terminal' or events[-1]['decision']!=prediction['decision']:
        raise ValueError('missing/changed terminal host record or event sequence')
    for event in events:
        if event['event']=='reserve':
            if pending is not None:
                raise ValueError('overlapping unclosed reservations')
            aid=event['action']['action_id']
            if aid not in catalog or aid in seen:
                raise ValueError('unknown/repeated action')
            expected_action=json.loads(json.dumps(asdict(catalog[aid])))
            actual_action=copy.deepcopy(event['action'])
            expected_action['args_json']=action_input(expected_action['args_json'])
            actual_action['args_json']=action_input(actual_action['args_json'])
            if not strict_equal(actual_action,expected_action):
                raise ValueError('reserved action differs from complete public catalog input')
            pending=aid;seen.add(aid);calls+=1;cost+=catalog[aid].upper_cost
            budget=case['data']['task']['budget']
            expected_reservation=dict(calls=calls,cost_units=cost,remaining_calls=budget['calls']-calls,
                                      remaining_cost=budget['cost_units']-cost,
                                      input_snapshot=snapshot_hash(dict(candidate=data,sources=sources)))
            if any(not strict_equal(event.get(k),v) for k,v in expected_reservation.items()):
                raise ValueError('changed reservation accounting or input snapshot')
        elif event['event']=='tool_result':
            aid=event['action_id']
            if aid!=pending or case['outcomes'][aid]!=dict(status=event['status'],payload=event['payload']):
                raise ValueError('unexecuted or changed tool observation')
            pending=None
            if event['status']=='ok':
                payload=event['payload']
                sources.update(copy.deepcopy(payload.get('sources',{})))
                for name,key in (('evidence','eid'),('bindings','bid')):
                    indexed={row[key]:row for row in data[name]}
                    indexed.update({row[key]:copy.deepcopy(row) for row in payload.get(name,[])})
                    data[name]=list(indexed.values())
    budget=case['data']['task']['budget']
    if pending is not None or calls>budget['calls'] or cost>budget['cost_units'] or calls!=prediction['calls'] or cost!=prediction['cost_units']:
        raise ValueError('invalid budget/reservation accounting')
    if data!=prediction['observed_bundle'] or sources!=prediction['observed_sources']:
        raise ValueError('reported observations differ from opened host records')
    return data,sources


def score(case,prediction):
    decision=prediction['decision'];status=decision['status']
    complete=status=='COMPLETE';correct=False;reason='not completed';valid_trace=False
    try:
        data,sources=reconstruct(case,prediction)
        valid_trace=True
        if complete:
            validate_details(decision,data,sources)
            if not case['solvable'] or case['min_calls'] is None:
                raise ValueError('no budget-feasible solution in the independently frozen label')
            gold=case['gold'];group=decision['selected_group']
            if list(group)!=gold['group']:
                raise ValueError('wrong experiment group')
            claims={c['field']:c for c in decision['claims']}
            if len(claims)!=len(decision['claims']) or set(claims)!=set(gold['values']):
                raise ValueError('missing/duplicate answer field')
            evidence={e['eid']:e for e in data['evidence']};bindings={b['bid']:b for b in data['bindings']}
            for field,claim in claims.items():
                answer=normalized(field,claim['normalized_value'],claim['unit'])
                expected=normalized(field,gold['values'][field],gold['units'][field])
                if answer!=expected or type(answer[0]) is not type(expected[0]):
                    raise ValueError('changed answer value or dimension')
                if not claim['eids'] or any(eid not in gold['allowed_eids'][field] for eid in claim['eids']):
                    raise ValueError('unallowed source combination')
                for eid in claim['eids']:
                    e=evidence[eid];source=sources[e['receipt_id']]
                    rows=[r for r in source['records'] if r['locator']==e['locator']]
                    if len(rows)!=1:
                        raise ValueError('unopened locator')
                    row=rows[0]
                    actual=[source['paper'],source['revision'],row['sample'],row['experiment']]
                    if actual!=group or row['field']!=field or row['status']!='active' or e['status']!='active':
                        raise ValueError('cross-group or withdrawn source')
                    if type(e['raw']) is not type(row['value']) or e['raw']!=row['value'] or e['unit']!=row['unit']:
                        raise ValueError('source value was changed')
                    if normalized(field,row['value'],row['unit'])!=expected:
                        raise ValueError('source cannot reconstruct actual answer')
                    if not e['binding_ids']:
                        raise ValueError('missing binding')
                    for bid in e['binding_ids']:
                        b=bindings[bid]
                        if b['receipt_id']!=e['receipt_id'] or b['locator']!=e['locator'] or [b['group'][k] for k in ('paper','revision','sample','experiment')]!=actual:
                            raise ValueError('unsupported binding')
                # Every observed same-group fact must agree; do not trust product PASS.
                for source in sources.values():
                    for row in source['records']:
                        g=[source['paper'],source['revision'],row['sample'],row['experiment']]
                        if g==group and row['field']==field and row['status']=='active' and row['value'] is not None:
                            if normalized(field,row['value'],row['unit'])!=expected:
                                raise ValueError('unresolved counterevidence')
            correct=True;reason='independent source join and gold answer agree'
    except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
        reason=str(exc)
    applicable=status!='NOT_APPLICABLE' or not valid_trace
    return dict(complete=complete,correct=correct,reason=reason,solvable=case['solvable'],
                variant=case['variant'],status=status,cost=prediction['cost_units'],calls=prediction['calls'],
                latency_ms=prediction['elapsed_ms'],applicable=applicable,
                disposition_correct=valid_trace and (correct if complete else status in case['acceptable_status']))


def ratio(top,bottom):
    return top/bottom if bottom else None


def metrics(rows):
    applicable=[r for r in rows if r['applicable']]
    n=len(applicable);c=sum(r['complete'] for r in applicable);t=sum(r['correct'] for r in applicable)
    solvable=[r for r in applicable if r['solvable']]
    recoverable=[r for r in applicable if r['variant']=='recoverable']
    latency=sorted(r['latency_ms'] for r in applicable)
    return dict(total_runs=len(rows),applicable=n,not_applicable=len(rows)-n,completed=c,correct=t,
                wrong_completions=c-t,solvable=len(solvable),recoverable_count=len(recoverable),
                overall_wrong_completion_rate=ratio(c-t,n),wrong_among_completed=ratio(c-t,c),coverage=ratio(c,n),
                success_yield=ratio(t,n),recoverable_joint_success_rate=ratio(sum(r['correct'] for r in recoverable),len(recoverable)),
                solvable_success_rate=ratio(sum(r['correct'] for r in solvable),len(solvable)),
                wrong_abandonment_rate=ratio(sum(r['status'] in ('INCOMPLETE','REVIEW') for r in solvable),len(solvable)),
                disposition_rate=ratio(sum(r['disposition_correct'] for r in applicable),n),
                errors=sum(r['status']=='ERROR' for r in applicable),total_cost=sum(r['cost'] for r in applicable),
                calls=sum(r['calls'] for r in applicable),cost_per_success=ratio(sum(r['cost'] for r in applicable),t),
                latency_p50_ms=statistics.median(latency) if latency else None,
                latency_p95_ms=latency[max(0,math.ceil(len(latency)*.95)-1)] if latency else None)
