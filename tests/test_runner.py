import copy
from dataclasses import fields
import json
from pathlib import Path
import tempfile
import unittest

from omniagent.runner import Action, OfflineTools, PublicView, run
from tests.helpers import bundle


def scenario(calls=1, costs=3, reverse=False, returned_false=True):
    d, s = bundle()
    d['task']['budget'].update(calls=calls,cost_units=costs)
    d['bindings'][2]['group']['experiment']='B'
    s['source']['records'][2]['experiment']='B'
    new=copy.deepcopy(s['source']);new['records']=[new['records'][2]]
    new['records'][0].update(experiment='A', value=not returned_false)
    b=copy.deepcopy(d['bindings'][2]); b.update(bid='b3',receipt_id='extra');b['group']['experiment']='A'
    e=copy.deepcopy(d['evidence'][2]);e.update(eid='e3',receipt_id='extra',binding_ids=['b3'],raw=not returned_false,normalized=not returned_false)
    payload=dict(sources={'extra':new},bindings=[b],evidence=[e])
    action=Action('q7','read_structured','{"page":"p7"}',(('P1','v1','X','A'),),('donor_added',),'value',1,100)
    empty=Action('q2','read_structured','{"page":"p2"}',(('P1','v1','X','B'),),('rate',),'value',1,100)
    catalog=(action,empty) if not reverse else (empty,action)
    return d,s,catalog,{'q7':dict(status='ok',payload=payload),'q2':dict(status='ok',payload={})}


class RunnerTests(unittest.TestCase):
    def test_last_call_success(self):
        d,s,a,out=scenario()
        result=run(d,s,a,OfflineTools(out),policy='F')
        self.assertEqual(result.decision.status,'COMPLETE')
        self.assertEqual((result.calls,result.cost_units),(1,1))

    def test_fixed_order_changes_and_gap_hint_still_works(self):
        for reverse,expected in [(False,'COMPLETE'),(True,'INCOMPLETE')]:
            d,s,a,out=scenario(reverse=reverse)
            self.assertEqual(run(d,s,a,OfflineTools(out),policy='D').decision.status,expected)
            self.assertEqual(run(d,s,a,OfflineTools(out),policy='F').decision.status,'COMPLETE')

    def test_zero_budget_checks_existing_first(self):
        d,s,a,out=scenario(calls=0)
        self.assertEqual(run(d,s,a,OfflineTools(out)).calls,0)
        d,s=bundle();d['task']['budget']['calls']=0
        self.assertEqual(run(d,s,(),OfflineTools({})).decision.status,'COMPLETE')

    def test_cost_insufficient(self):
        d,s,a,out=scenario(costs=0)
        result=run(d,s,a,OfflineTools(out))
        self.assertEqual(result.decision.status,'INCOMPLETE')
        self.assertEqual(result.calls,0)

    def test_true_is_not_false(self):
        d,s,a,out=scenario(returned_false=False)
        self.assertEqual(run(d,s,a,OfflineTools(out)).decision.status,'INCOMPLETE')

    def test_timeout_and_empty_are_charged_once(self):
        for status in ('timeout','ok'):
            d,s,a,out=scenario(calls=3)
            out['q7']=dict(status=status,payload={})
            result=run(d,s,a[:1],OfflineTools(out))
            self.assertEqual((result.calls,result.cost_units),(1,1))
            self.assertEqual(result.decision.status,'INCOMPLETE')

    def test_misleading_hint_does_not_prove_binding(self):
        d,s,a,out=scenario()
        out['q7']['payload']['bindings'][0]['group']['experiment']='B'
        result=run(d,s,a,OfflineTools(out))
        self.assertEqual(result.decision.status,'INCOMPLETE')

    def test_duplicate_input_not_free_retry(self):
        d,s,a,out=scenario(calls=3)
        alias=Action('alias',a[1].tool,a[1].args_json,a[1].hint_groups,a[1].hint_fields,'value',1,100)
        out['alias']=dict(status='ok',payload={})
        result=run(d,s,(a[1],alias),OfflineTools(out),policy='D')
        self.assertEqual(result.calls,1)

    def test_public_view_has_no_hidden_payload_or_gold(self):
        names={f.name for f in fields(PublicView)}
        self.assertEqual(names,{'task','evidence','findings','catalog','remaining_calls','remaining_cost','history'})
        d,s,a,out=scenario()
        views=[]
        def observer(view):
            views.append(view)
            return view.catalog[0] if view.catalog else None
        run(d,s,a,OfflineTools(out),policy=observer)
        self.assertNotIn('payload',repr(views[0]))
        self.assertNotIn('source_revision',repr(views[0]))

    def test_hidden_outcome_changes_do_not_change_first_policy_input(self):
        observed=[]
        for answer in (True,False):
            d,s,a,out=scenario(returned_false=answer)
            def recorder(view):
                observed.append(repr(view))
                return None
            run(d,s,a,OfflineTools(out),policy=recorder)
        self.assertEqual(observed[0],observed[1])

    def test_real_zero_timeout_does_not_add_evidence(self):
        d,s,a,out=scenario();d['task']['budget']['timeout_ms']=0
        result=run(d,s,a,OfflineTools(out))
        self.assertEqual((result.decision.status,result.calls),('INCOMPLETE',1))

    def test_all_reads_complete_catalog_when_needed(self):
        d,s,a,out=scenario(calls=3)
        result=run(d,s,a,OfflineTools(out),policy='All')
        self.assertEqual(result.decision.status,'COMPLETE')
        self.assertEqual(result.calls,2)

    def test_trace_and_runtime_error(self):
        d,s,a,out=scenario();out['q7']=dict(status='error',payload={})
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'events.jsonl'
            result=run(d,s,a,OfflineTools(out),trace_path=path)
            self.assertEqual(result.decision.status,'ERROR')
            events=[json.loads(line) for line in path.read_text().splitlines()]
            kinds=[e['event'] for e in events]
            self.assertLess(kinds.index('reserve'),kinds.index('tool_result'))
            self.assertEqual(events[-1]['event'],'terminal')
            self.assertEqual(result.calls,1)
