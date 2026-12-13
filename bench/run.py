"""python -m bench.run --split dev --offline [--out DIRECTORY]."""
import argparse
import copy
import csv
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
from time import perf_counter
import uuid

from omniagent.runner import OfflineTools, apply_payload, run
from .fixtures import cases
from .score import metrics, score

METHODS=('C','D','F','J','M','V','All')
BUDGETS=(0,1,2,3,5)


def jsonable(value):
    return json.loads(json.dumps(value,ensure_ascii=False))


def weak_predict(initial,initial_sources,catalog,service):
    """Benchmark-only C: fixed order + individually populated fields, deliberately unsafe."""
    started=perf_counter();data=copy.deepcopy(initial);sources=copy.deepcopy(initial_sources)
    events=[dict(seq=0,event='initial',candidate=copy.deepcopy(data),sources=copy.deepcopy(sources),budget=data['task']['budget'])]
    calls=cost=0
    chosen=[]
    def gate():
        by={}
        for e in data['evidence']:
            if e['raw'] is not None and e['status']=='active':by.setdefault(e['field'],e)
        if not all(f in by for f in data['task']['required']):return None
        bindings={b['bid']:b for b in data['bindings']}
        first=by[data['task']['required'][0]]
        group=bindings[first['binding_ids'][0]]['group']
        return dict(status='COMPLETE',reason='BENCHMARK ONLY: independent field presence',
                    selected_group=[group[k] for k in ('paper','revision','sample','experiment')],
                    claims=[dict(field=f,normalized_value=by[f]['normalized'],unit=by[f]['unit'],
                                 eids=[by[f]['eid']],transform_id=data['task']['validators'][f]) for f in data['task']['required']],
                    citations=[dict(eid=by[f]['eid'],receipt_id=by[f]['receipt_id'],
                        artifact_sha256=sha256(json.dumps(sources[by[f]['receipt_id']],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                        source_revision=sources[by[f]['receipt_id']]['source_revision'],locator=by[f]['locator'],
                        group=[bindings[by[f]['binding_ids'][0]]['group'][k] for k in ('paper','revision','sample','experiment')],
                        field=f,raw=by[f]['raw'],raw_unit=by[f]['unit'],normalized_value=by[f]['normalized'],unit=by[f]['unit'],
                        binding_ids=by[f]['binding_ids'],extractor_version='structured_v1') for f in data['task']['required']])
    decision=gate()
    for action in catalog:
        if decision:break
        budget=data['task']['budget']
        if calls>=budget['calls'] or cost+action.upper_cost>budget['cost_units']:break
        calls+=1;cost+=action.upper_cost;chosen.append(action.action_id)
        events.append(dict(seq=len(events),event='reserve',action=asdict(action),calls=calls,cost_units=cost,
                           remaining_calls=budget['calls']-calls,remaining_cost=budget['cost_units']-cost,
                           input_snapshot=sha256(json.dumps(dict(candidate=data,sources=sources),ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()))
        outcome=service.execute(action)
        events.append(dict(seq=len(events),event='tool_result',action_id=action.action_id,**outcome))
        if outcome['status']=='ok':data,sources=apply_payload(data,sources,outcome['payload'])
        decision=gate()
    decision=decision or dict(status='INCOMPLETE',reason='no fields within budget',selected_group=None,claims=[])
    events.append(dict(seq=len(events),event='terminal',decision=decision,calls=calls,cost_units=cost))
    return jsonable(dict(decision=decision,calls=calls,cost_units=cost,elapsed_ms=(perf_counter()-started)*1000,
                         observed_bundle=data,observed_sources=sources,events=events))


def predict(case,method):
    if method=='C':return weak_predict(case['data'],case['sources'],case['catalog'],OfflineTools(case['outcomes']))
    result=run(case['data'],case['sources'],case['catalog'],OfflineTools(case['outcomes']),policy=method,
               expected_task=case['data']['task'])
    return jsonable(dict(decision=asdict(result.decision),calls=result.calls,cost_units=result.cost_units,
                        elapsed_ms=result.elapsed_ms,observed_bundle=json.loads(result.bundle_json),
                        observed_sources=json.loads(result.sources_json),events=[json.loads(e) for e in result.events]))


def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument('--split',choices=['dev'],required=True)
    parser.add_argument('--offline',action='store_true',required=True)
    parser.add_argument('--out',default='bench/runs')
    args=parser.parse_args(argv)
    rid=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]
    dest=Path(args.out)/rid;dest.mkdir(parents=True,exist_ok=False)
    root=Path(__file__).resolve().parents[1]
    hashes={p.relative_to(root).as_posix():sha256(p.read_bytes()).hexdigest()
            for directory in ('omniagent','bench') for p in (root/directory).glob('*.py')}
    public=[];private=[];gold=[]
    for budget in BUDGETS:
        for case in cases(budget):
            key=f'{case["case_id"]}-b{budget}'
            public.append(dict(id=key,candidate=case['data'],sources=case['sources'],catalog=[asdict(a) for a in case['catalog']]))
            private.append(dict(id=key,outcomes=case['outcomes']))
            gold.append(dict(id=key,family=case['family'],variant=case['variant'],gold=case['gold'],
                             solvable=case['solvable'],min_calls=case['min_calls'],acceptable_status=case['acceptable_status']))
    def write(name,value):
        (dest/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    write('public.json',public);write('host-tools.json',private);write('gold.json',gold)
    manifest=dict(run_id=rid,status='running',command=[sys.executable,'-m','bench.run']+sys.argv[1:],
                  python=sys.version,platform=platform.platform(),processor=platform.processor(),
                  code_sha256=hashes,methods=METHODS,budgets=BUDGETS,primary_budget=3,
                  split='dev',families=[f'synthetic-{i:02d}' for i in range(6)],reserved_families=['synthetic-06','synthetic-07'],
                  cases_per_budget=24,runs_planned=840,seed='deterministic fixture construction, per-family 20261213+index; not model sampling',
                  hardware='CPU only; no GPU or network',repeats='one deterministic run; semantic-repeat regression, no statistical independence claim',
                  data_hashes={name:sha256((dest/name).read_bytes()).hexdigest() for name in ('public.json','host-tools.json','gold.json')},
                  source_type='synthetic authored developer fixtures; no natural agent error data',git_state='workspace has no git repository; code byte hashes recorded')
    write('manifest.json',manifest)  # Written before the first evaluated run.
    rows=[];predictions=[];failures=[];all_events=[]
    try:
        for budget in BUDGETS:
            for case in cases(budget):
                for method in METHODS:
                    pred=predict(case,method);outcome=score(case,pred)
                    meta=dict(id=case['case_id'],family=case['family'],variant=case['variant'],budget=budget,method=method)
                    rows.append({**meta,**outcome})
                    predictions.append(dict(**meta,**pred,score=outcome))
                    for event in pred['events']:all_events.append(dict(run=meta,**event))
                    if outcome['complete'] and not outcome['correct']:
                        failures.append(f'{meta}: {outcome["reason"]}')
        grouped=[]
        for budget in BUDGETS:
            for method in METHODS:
                subset=[r for r in rows if r['budget']==budget and r['method']==method]
                grouped.append(dict(budget=budget,method=method,**metrics(subset)))
        # All comparisons share the exact subset on which All is applicable.
        comparable=[]
        for budget in BUDGETS:
            allowed={r['id'] for r in rows if r['budget']==budget and r['method']=='All' and r['applicable']}
            for method in METHODS:
                comparable.append(dict(budget=budget,method=method,**metrics([r for r in rows if r['budget']==budget and r['method']==method and r['id'] in allowed])))
        write('metrics.json',grouped);write('comparable-all.json',comparable)
        write('family-results.json',[dict(family=f,budget=b,method=m,**metrics([r for r in rows if r['family']==f and r['budget']==b and r['method']==m]))
                                    for f in manifest['families'] for b in BUDGETS for m in METHODS])
        with (dest/'metrics.csv').open('w',newline='',encoding='utf-8') as handle:
            writer=csv.DictWriter(handle,fieldnames=list(grouped[0]));writer.writeheader();writer.writerows(grouped)
        for name,values in [('predictions.jsonl',predictions),('events.jsonl',all_events)]:
            with (dest/name).open('w',encoding='utf-8') as handle:
                for value in values:handle.write(json.dumps(value,ensure_ascii=False)+'\n')
        (dest/'failures.md').write_text('# Incorrect completions (retained)\n\n'+'\n'.join(failures)+'\n',encoding='utf-8')
        manifest['status']='completed';manifest['runs_completed']=len(rows)
        write('manifest.json',manifest)
    except Exception as exc:
        manifest.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        write('manifest.json',manifest);raise
    print(dest)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
