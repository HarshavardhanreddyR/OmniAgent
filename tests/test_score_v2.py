import copy
import unittest

from bench.fixtures import make_case
from bench.run import predict
from bench.score import score


class SubmittedEvidenceV2(unittest.TestCase):
    def setUp(self):
        self.case=make_case(0,'recoverable',3)
        self.good=predict(self.case,'F')
        self.assertTrue(score(self.case,self.good)['correct'])

    def test_S1_detailed_citations_are_required_and_verified(self):
        changes=[('remove_all',None)]+[(key,value) for key,value in [
            ('locator','unopened/cell'),('receipt_id','unopened'),('artifact_sha256','0'*64),
            ('source_revision','other-version'),('raw',True),('raw_unit','kg'),
            ('normalized_value',True),('unit','kg'),('binding_ids',[]),('group',['P1','v1','X','B']),
            ('extractor_version','fake')]]
        for key,value in changes:
            with self.subTest(key=key):
                p=copy.deepcopy(self.good)
                if key=='remove_all':p['decision']['citations']=[]
                else:next(c for c in p['decision']['citations'] if c['field']=='donor_added')[key]=value
                p['events'][-1]['decision']=copy.deepcopy(p['decision'])
                self.assertFalse(score(self.case,p)['correct'])

    def test_S2_every_reserved_action_field_must_match_public_catalog(self):
        changes=[('args_json','{"page":"unopened"}'),('tool','fake'),('upper_cost',0),
                 ('timeout_ms',0),('kind','mapping'),('hint_groups',[]),('hint_fields',[])]
        for key,value in changes:
            with self.subTest(key=key):
                p=copy.deepcopy(self.good)
                next(e for e in p['events'] if e['event']=='reserve')['action'][key]=value
                self.assertFalse(score(self.case,p)['correct'])

    def test_C_has_real_individual_citations_even_when_the_join_is_wrong(self):
        clean=make_case(0,'clean',3)
        good=predict(clean,'C')
        self.assertTrue(score(clean,good)['correct'])
        self.assertEqual({c['eid'] for c in good['decision']['citations']},
                         {eid for c in good['decision']['claims'] for eid in c['eids']})
        bad=predict(self.case,'C')
        self.assertEqual(len(bad['decision']['citations']),3)
        result=score(self.case,bad)
        self.assertFalse(result['correct'])
        self.assertNotIn('citation',result['reason'])

    def test_tool_argument_formatting_does_not_change_its_semantics(self):
        import json
        p=copy.deepcopy(self.good)
        event=next(e for e in p['events'] if e['event']=='reserve')
        event['action']['args_json']=json.dumps(json.loads(event['action']['args_json']),indent=2)
        self.assertTrue(score(self.case,p)['correct'])
