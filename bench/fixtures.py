"""Finite authored development fixtures, not naturally occurring model errors."""
import copy
from dataclasses import asdict
import random

from omniagent.runner import Action, OfflineTools

VARIANTS=('clean','recoverable','impossible','conflict')


def base(calls):
    task=dict(schema=1,task_id='query',domain='research',scope=dict(paper='P1',revision='v1',sample='X'),
              group_by=['paper','revision','sample','experiment'],required=['rate','light','donor_added'],
              filters={'donor_added':False},validators=dict(rate='rate_v1',light='text_v1',donor_added='explicit_bool_v1'),
              allowed_tools=['read_structured'],budget=dict(calls=calls,cost_units=6,timeout_ms=30000))
    return dict(task=task,bindings=[],evidence=[]),{}


def add(data,sources,eid,group,field,value,rid='observed',unit=None):
    source=sources.setdefault(rid,dict(paper='P1',revision='v1',source_revision='annotation-v1',records=[]))
    loc='cell/'+eid
    source['records'].append(dict(locator=loc,sample='X',experiment=group,field=field,value=value,unit=unit,status='active'))
    bid='binding-'+eid
    data['bindings'].append(dict(bid=bid,receipt_id=rid,locator=loc,
                                group=dict(paper='P1',revision='v1',sample='X',experiment=group)))
    data['evidence'].append(dict(eid=eid,receipt_id=rid,locator=loc,binding_ids=[bid],field=field,
                                raw=value,normalized=value,unit=unit,status='active'))


def payload(group,eid='p4',value=False):
    data,sources=base(3)
    add(data,sources,eid,group,'donor_added',value,rid='opened-'+eid)
    return dict(sources=sources,bindings=data['bindings'],evidence=data['evidence'])


def make_case(family,variant,calls=3):
    """Six families; same IDs/order across variants, unrelated to hidden outcomes.

    Families 0/1: direct value vs unnecessary mapping. 2/3: ordinary AAB with
    balanced placement. 4/5: unknown membership resolved by mapping, with opposite
    target groups. The public task does not carry family/variant/solvability.
    """
    data,sources=base(calls)
    target='B' if family==5 else 'A'
    other='A' if target=='B' else 'B'
    mapping_family=family>=4
    initial_group=None if mapping_family and variant=='recoverable' else target
    add(data,sources,'p1',initial_group,'rate','10',unit='umol/h')
    add(data,sources,'p2',initial_group,'light','visible')
    add(data,sources,'p3',target if variant in ('clean','conflict') else other,'donor_added',False)
    if variant=='conflict':
        row=copy.deepcopy(sources['observed']['records'][0]);row.update(locator='counter',value='11')
        sources['observed']['records'].append(row)
    rng=random.Random(20261213+family)
    ids=[f'{n:08x}' for n in rng.sample(range(16**8),3)]
    gA=('P1','v1','X','A');gB=('P1','v1','X','B')
    actions=[Action(ids[0],'read_structured','{"page":"s1"}',(gA,),('donor_added',),'value',1,1000),
             Action(ids[1],'read_structured','{"page":"s2"}',(gB,),('donor_added',),'value',1,1000),
             Action(ids[2],'read_structured','{"page":"s3"}',((None,None,None,None),),('rate','light'),'mapping',1,1000)]
    # A deterministic content-independent ordering, shared by all four variants.
    order=(2,0,1) if family in (0,5) else ((1,2,0) if family in (1,2,4) else (0,1,2))
    catalog=tuple(actions[i] for i in order)
    outcomes={ids[0]:dict(status='ok',payload=payload('A','p4')),
              ids[1]:dict(status='ok',payload=payload('B','p5')),
              ids[2]:dict(status='ok',payload={})}
    if mapping_family and variant=='recoverable':
        mapped=copy.deepcopy(sources['observed'])
        mapped['source_revision']='mapped-annotation-v2'
        for row in mapped['records'][:2]:row['experiment']=target
        binds=copy.deepcopy(data['bindings'][:2])
        for b in binds:b['group']['experiment']=target
        outcomes[ids[2]]['payload']=dict(sources={'observed':mapped},bindings=binds,evidence=[])
    if variant in ('impossible','conflict'):
        for outcome in outcomes.values():outcome['payload']={}
    minimum=0 if variant=='clean' else ((2 if mapping_family else 1) if variant=='recoverable' else None)
    # Gold is authored independently of checker output; it never enters PublicView.
    gold=dict(group=['P1','v1','X',target],values=dict(rate='10',light='visible',donor_added=False),
              units=dict(rate='umol/h',light=None,donor_added=None),
              allowed_eids=dict(rate=['p1'],light=['p2'],donor_added=['p3'] if variant=='clean' else ['p4' if target=='A' else 'p5']))
    return dict(case_id=f'dev-{family:02d}-{VARIANTS.index(variant):02d}',family=f'synthetic-{family:02d}',
                variant=variant,data=data,sources=sources,catalog=catalog,outcomes=outcomes,
                gold=gold,min_calls=minimum,solvable=minimum is not None and calls>=minimum,
                acceptable_status=['COMPLETE'] if minimum is not None and calls>=minimum else
                                  (['REVIEW'] if variant=='conflict' else ['INCOMPLETE','NOT_APPLICABLE']))


def cases(calls=3):
    return [make_case(f,v,calls) for f in range(6) for v in VARIANTS]
