"""Small offline CPU runner. Policies never receive the tool service or its data."""
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import copy
import json
from pathlib import Path
from time import perf_counter

from .contracts import (Decision, GROUP_KEYS, InputError, integer, loads, obj,
                        parse_bundle, strings, text)
from .evaluate import check_untrusted
from .host import canonical


@dataclass(frozen=True)
class Action:
    action_id: str
    tool: str
    args_json: str
    hint_groups: tuple
    hint_fields: tuple
    kind: str
    upper_cost: int
    timeout_ms: int


@dataclass(frozen=True)
class PublicView:
    task: object
    evidence: tuple
    findings: tuple
    catalog: tuple
    remaining_calls: int
    remaining_cost: int
    history: tuple


@dataclass(frozen=True)
class RunResult:
    decision: Decision
    calls: int
    cost_units: int
    elapsed_ms: float
    events: tuple
    bundle_json: str
    sources_json: str


class OfflineTools:
    """Host-only fixture server; no payload accessor is passed to a policy."""
    def __init__(self, outcomes):
        self.__outcomes = copy.deepcopy(outcomes)

    def execute(self, action):
        if action.action_id not in self.__outcomes:
            raise RuntimeError('tool action is unavailable')
        outcome = copy.deepcopy(self.__outcomes[action.action_id])
        obj(outcome, ('status', 'payload'), '$.tool_result')
        if outcome['status'] not in ('ok','timeout','error'):
            raise InputError('$.tool_result.status: unregistered status')
        return outcome


def validate_action(action):
    if type(action) is not Action:
        raise InputError('$.catalog: expected immutable Action')
    for name in ('action_id','tool','args_json'):
        text(getattr(action,name),'$.catalog.'+name)
    args = loads(action.args_json)
    if type(args) is not dict:
        raise InputError('$.catalog.args_json: expected JSON object')
    if action.kind not in ('mapping','value'):
        raise InputError('$.catalog.kind: expected mapping or value')
    integer(action.upper_cost,'$.catalog.upper_cost')
    integer(action.timeout_ms,'$.catalog.timeout_ms')
    if type(action.hint_groups) is not tuple or any(type(g) is not tuple or len(g)!=4 or
            any(v is not None and (type(v) is not str or not v.strip()) for v in g) for g in action.hint_groups):
        raise InputError('$.catalog.hint_groups: expected immutable four-part scope hints')
    if type(action.hint_fields) is not tuple or any(f not in ('rate','light','donor_added') for f in action.hint_fields):
        raise InputError('$.catalog.hint_fields: unregistered or mutable hints')


def parse_catalog(raw):
    if type(raw) is not list:
        raise InputError('$.catalog: expected array')
    catalog = []
    for data in raw:
        obj(data, ('action_id','tool','args_json','hint_groups','hint_fields','kind','upper_cost','timeout_ms'), '$.catalog')
        if type(data['hint_groups']) is not list:
            raise InputError('$.catalog.hint_groups: expected array')
        if any(type(g) is not list for g in data['hint_groups']):
            raise InputError('$.catalog.hint_groups: expected group arrays')
        a=Action(data['action_id'],data['tool'],data['args_json'],tuple(tuple(g) for g in data['hint_groups']),
                 strings(data['hint_fields'],'$.catalog.hint_fields',allow_empty=True),data['kind'],data['upper_cost'],data['timeout_ms'])
        validate_action(a);catalog.append(a)
    return tuple(catalog)


def choose(view, policy):
    actions = view.catalog
    if not actions:
        return None
    if policy == 'D':
        return actions[0]
    known = {f.group for f in view.findings}
    gaps = {g:{f.field for f in view.findings if f.group==g and f.state!='PASS'} for g in known}
    if policy == 'J':
        matched = [a for a in actions if any(None not in g and g in known for g in a.hint_groups)]
        return (matched or list(actions))[0]
    if policy == 'M':
        mapped = [a for a in actions if a.kind=='mapping']
        if mapped:
            return mapped[0]
    # Only known, exactly hinted group relations are used for gap routing.
    # This is a hint; it never changes evidence or certifies the returned group.
    ranked = []
    for index,a in enumerate(actions):
        for g in a.hint_groups:
            if g in gaps and None not in g and gaps[g].intersection(a.hint_fields):
                ranked.append((len(gaps[g]),-len(gaps[g].intersection(a.hint_fields)),a.upper_cost,index,a))
    if policy == 'V':
        values = [entry for entry in ranked if entry[-1].kind=='value']
        if values:
            return min(values,key=lambda x:x[:-1])[-1]
        values = [a for a in actions if a.kind=='value']
        if values:
            return values[0]
    return min(ranked,key=lambda x:x[:-1])[-1] if ranked else actions[0]


def apply_payload(data, sources, payload):
    """Apply an actually returned host observation. Updates are explicit by ID."""
    obj(payload, (), '$.tool_result.payload', ('sources','bindings','evidence'))
    updated, observed = copy.deepcopy(data), copy.deepcopy(sources)
    if 'sources' in payload:
        if type(payload['sources']) is not dict:
            raise InputError('$.tool_result.payload.sources: expected object')
        observed.update(payload['sources'])
    for name,key in (('bindings','bid'),('evidence','eid')):
        rows=payload.get(name,[])
        if type(rows) is not list or any(type(r) is not dict or key not in r for r in rows):
            raise InputError('$.tool_result.payload.'+name+': invalid update array')
        ids=[r[key] for r in rows]
        if any(type(v) is not str for v in ids) or len(set(ids))!=len(ids):
            raise InputError('$.tool_result.payload.'+name+': duplicate or invalid ID')
        by_id={r[key]:r for r in updated[name]}
        by_id.update({r[key]:r for r in rows})
        updated[name]=list(by_id.values())
    return updated, observed


def run(data, sources, catalog, service, policy='F', trace_path=None, *, expected_task=None):
    if not callable(policy) and policy not in ('D','F','J','M','V','All'):
        raise InputError('$.policy: supported production policies D,F,J,M,V,All; C is benchmark-only')
    bundle = parse_bundle(data)
    locked = bundle.task if expected_task is None else expected_task
    check_untrusted(data,sources,expected_task=locked)  # Caller errors are input errors, not tool failures.
    for action in catalog:
        validate_action(action)
        if action.tool not in bundle.task.allowed_tools:
            raise InputError('$.catalog.tool: not allowed by task')
    if len({a.action_id for a in catalog}) != len(catalog):
        raise InputError('$.catalog.action_id: duplicate ID')
    limits = dict(bundle.task.budget)
    current, observed = copy.deepcopy(data), copy.deepcopy(sources)
    calls, cost, used, tried, history, events = 0,0,set(),set(),[],[]
    started=perf_counter()
    path=Path(trace_path) if trace_path else None
    if path:
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():
            raise InputError('$.trace_path: existing trace must not be overwritten')
    def emit(event, **values):
        row=canonical(dict(seq=len(events),event=event,**values))
        events.append(row)
        if path:
            with path.open('a',encoding='utf-8') as handle:
                handle.write(row+'\n')
    emit('initial',candidate=current,sources=observed,budget=limits)
    while True:
        try:
            decision=check_untrusted(current,observed,expected_task=locked)
        except (InputError,ValueError,TypeError) as exc:
            decision=Decision('ERROR','invalid observed tool result: '+str(exc))
        emit('observation',decision=asdict(decision),calls=calls,cost_units=cost)
        all_pending = policy=='All' and calls>0 and any(a.action_id not in used for a in catalog)
        if decision.status in ('ERROR','OUTPUT_MISMATCH') or (decision.status in ('COMPLETE','REVIEW') and not all_pending):
            break
        # All is qualified against the ENTIRE public catalog, before ordinary
        # zero-budget and per-action affordability filters can remove any row.
        # Initial COMPLETE/REVIEW above remain zero-call exceptions.
        if policy=='All' and calls==0 and catalog:
            keys=[(a.tool,canonical(loads(a.args_json))) for a in catalog]
            if len(set(keys))!=len(keys):
                decision=replace(decision,status='NOT_APPLICABLE',
                                 reason='ALL_DUPLICATE_INPUT: full catalog has repeated logical requests');break
            if len(catalog)>limits['calls'] or sum(a.upper_cost for a in catalog)>limits['cost_units']:
                decision=replace(decision,status='NOT_APPLICABLE',
                                 reason='All entire catalog exceeds the call or total-cost budget');break
        if calls>=limits['calls']:
            decision=replace(decision,reason='BUDGET_CALLS: '+decision.reason);break
        snapshot=sha256(canonical(dict(candidate=current,sources=observed)).encode()).hexdigest()
        available=tuple(a for a in catalog if a.action_id not in used and
                        (a.tool,canonical(loads(a.args_json)),snapshot) not in tried and a.upper_cost<=limits['cost_units']-cost)
        if not available:
            reason='BUDGET_COST' if any(a.action_id not in used and a.upper_cost>limits['cost_units']-cost for a in catalog) else 'NO_ACTION_OR_PROGRESS'
            decision=replace(decision,reason=reason+': '+decision.reason);break
        view=PublicView(bundle.task,parse_bundle(current).evidence,decision.findings,available,
                        limits['calls']-calls,limits['cost_units']-cost,tuple(history))
        selected=policy(view) if callable(policy) else choose(view,'D' if policy=='All' else policy)
        if selected is None:
            decision=replace(decision,reason='NO_ACTION: policy stopped');break
        if selected not in available:
            decision=Decision('ERROR','policy selected an unavailable action');break
        used.add(selected.action_id)
        tried.add((selected.tool,canonical(loads(selected.args_json)),snapshot))
        calls+=1;cost+=selected.upper_cost
        emit('reserve',action=asdict(selected),calls=calls,cost_units=cost,remaining_calls=limits['calls']-calls,
             remaining_cost=limits['cost_units']-cost,input_snapshot=snapshot)
        try:
            tool_started=perf_counter()
            outcome=service.execute(selected)
            if (perf_counter()-tool_started)*1000 > min(selected.timeout_ms,limits['timeout_ms']):
                outcome=dict(status='timeout',payload={})
            emit('tool_result',action_id=selected.action_id,status=outcome['status'],payload=outcome['payload'])
            history.append((selected.action_id,outcome['status']))
            if outcome['status']=='error':
                decision=Decision('ERROR','offline tool returned a runtime failure');break
            if outcome['status']=='timeout' and policy=='All':
                decision=Decision('INCOMPLETE','ALL_READ_FAILED: timeout prevented full-catalog observation');break
            if outcome['status']=='ok':
                current,observed=apply_payload(current,observed,outcome['payload'])
        except Exception as exc:
            decision=Decision('ERROR',f'offline tool failure: {type(exc).__name__}: {exc}')
            emit('tool_failure',action_id=selected.action_id,error=decision.reason);break
        # Timeout consumes the reservation. It adds no evidence and cannot retry
        # this input for free. A final successful call is checked at loop top.
    elapsed=(perf_counter()-started)*1000
    emit('terminal',decision=asdict(decision),calls=calls,cost_units=cost)
    return RunResult(decision,calls,cost,elapsed,tuple(events),canonical(current),canonical(observed))
