import copy
from dataclasses import replace
import json
import unittest

from omniagent.runner import OfflineTools,run
from tests.helpers import bundle
from tests.test_runner import scenario


class AllEligibilityV2(unittest.TestCase):
    def test_zero_calls_is_not_applicable_before_any_call(self):
        d,s,a,out=scenario(calls=0)
        r=run(d,s,a,OfflineTools(out),policy='All')
        self.assertEqual((r.decision.status,r.calls,r.cost_units),('NOT_APPLICABLE',0,0))

    def test_expensive_catalog_row_cannot_be_filtered_out(self):
        d,s,a,out=scenario(calls=2,costs=2,reverse=True)
        a=(replace(a[0],upper_cost=3),a[1])
        r=run(d,s,a,OfflineTools(out),policy='All')
        self.assertEqual((r.decision.status,r.calls,r.cost_units),('NOT_APPLICABLE',0,0))

    def test_catalog_total_cost_must_fit(self):
        d,s,a,out=scenario(calls=2,costs=1)
        r=run(d,s,a,OfflineTools(out),policy='All')
        self.assertEqual((r.decision.status,r.calls,r.cost_units),('NOT_APPLICABLE',0,0))

    def test_duplicate_logical_inputs_decline_all_without_partial_read(self):
        d,s,a,out=scenario(calls=3)
        alias=replace(a[0],action_id='alias')
        out['alias']=copy.deepcopy(out[a[0].action_id])
        r=run(d,s,(a[0],alias),OfflineTools(out),policy='All')
        self.assertEqual((r.decision.status,r.calls,r.cost_units),('NOT_APPLICABLE',0,0))
        self.assertIn('DUPLICATE',r.decision.reason)

    def test_timeout_after_support_is_not_all_complete(self):
        d,s,a,out=scenario(calls=2)
        out[a[1].action_id]=dict(status='timeout',payload={})
        r=run(d,s,a,OfflineTools(out),policy='All')
        self.assertEqual((r.decision.status,r.calls,r.cost_units),('INCOMPLETE',2,2))
        self.assertEqual(r.decision.claims,())
        self.assertIn('ALL_READ_FAILED',r.decision.reason)

    def test_initial_complete_and_conflict_are_zero_call_exceptions(self):
        d,s=bundle();d['task']['budget'].update(calls=0,cost_units=0)
        _,_,a,out=scenario()
        self.assertEqual(run(d,s,a,OfflineTools(out),policy='All').decision.status,'COMPLETE')
        row=copy.deepcopy(s['source']['records'][0]);row.update(locator='counter',value='11')
        s['source']['records'].append(row)
        r=run(d,s,a,OfflineTools(out),policy='All')
        self.assertEqual((r.decision.status,r.calls),('REVIEW',0))

    def test_empty_catalog_remains_incomplete(self):
        d,s,_,_=scenario(calls=0)
        self.assertEqual(run(d,s,(),OfflineTools({}),policy='All').decision.status,'INCOMPLETE')

    def test_other_policies_still_skip_unaffordable_actions(self):
        d,s,a,out=scenario(calls=2,costs=2,reverse=True)
        a=(replace(a[0],upper_cost=3),a[1])
        for policy in ('D','F','J','M','V'):
            self.assertEqual(run(d,s,a,OfflineTools(out),policy=policy).decision.status,'COMPLETE')

    def test_all_continues_after_intermediate_conflict(self):
        d,s,a,out=scenario(calls=2)
        source=copy.deepcopy(s['source'])
        row=copy.deepcopy(source['records'][0]);row.update(locator='counter',value='11')
        source['records'].append(row)
        out[a[0].action_id]['payload']['sources']['source']=source
        out[a[1].action_id]['payload']={'sources':{'source':copy.deepcopy(s['source'])}}
        r=run(d,s,a,OfflineTools(out),policy='All')
        self.assertEqual((r.decision.status,r.calls),('COMPLETE',2))
        states=[json.loads(event)['decision']['status'] for event in r.events if json.loads(event)['event']=='observation']
        self.assertIn('REVIEW',states)
