import copy
import unittest
from bench.fixtures import cases, make_case
from bench.score import metrics, score, normalized
from bench.run import predict


class IndependentScoreTests(unittest.TestCase):
    def test_scorer_does_not_round_long_exact_decimals(self):
        a=normalized('rate','10.0000000000000000000000000000001','umol/h')
        b=normalized('rate','10','umol/h')
        self.assertNotEqual(a,b)

    def test_invalid_trace_cannot_score_correct_rejection(self):
        case=make_case(2,'impossible',3)
        prediction=predict(case,'F')
        prediction['events']=[]
        result=score(case,prediction)
        self.assertFalse(result['disposition_correct'])

    def test_unsolvable_label_is_not_made_correct_by_gold_alone(self):
        from bench.fixtures import add
        case=make_case(2,'impossible',3)
        # Adversarial inconsistent fixture: a gold answer alone must not override
        # the explicit no-solution label. Also exercises a fully replayed trace.
        add(case['data'],case['sources'],'p4','A','donor_added',False,rid='extra')
        result=score(case,predict(case,'F'))
        self.assertFalse(result['correct'])

    def test_documented_100_60_54(self):
        rows=[dict(complete=i<60,correct=i<54,solvable=True,variant='recoverable',
                   status='COMPLETE' if i<60 else 'INCOMPLETE',cost=1,calls=1,latency_ms=1,applicable=True,
                   disposition_correct=i<54) for i in range(100)]
        result=metrics(rows)
        self.assertEqual(result['overall_wrong_completion_rate'],0.06)
        self.assertEqual(result['wrong_among_completed'],0.1)
        self.assertEqual(result['coverage'],0.6)

    def test_zero_denominators_and_degenerate_systems(self):
        self.assertIsNone(metrics([])['coverage'])
        for status in ('INCOMPLETE','COMPLETE','ERROR'):
            rows=[dict(complete=status=='COMPLETE',correct=False,solvable=True,variant='recoverable',
                       status=status,cost=0,calls=0,latency_ms=0,applicable=True,disposition_correct=False)]
            result=metrics(rows)
            self.assertEqual(result['success_yield'],0)
            self.assertEqual(result['errors'],int(status=='ERROR'))

    def test_independent_rejects_changed_answer_and_unobserved_citation(self):
        case=make_case(2,'recoverable',3)
        prediction=predict(case,'F')
        self.assertTrue(score(case,prediction)['correct'])
        bad=copy.deepcopy(prediction);bad['decision']['claims'][0]['normalized_value']='100'
        bad['events'][-1]['decision']=copy.deepcopy(bad['decision'])
        result=score(case,bad)
        self.assertFalse(result['correct'])
        self.assertIn('changed answer',result['reason'])
        bad=copy.deepcopy(prediction);bad['decision']['claims'][2]['eids']=['unopened']
        bad['events'][-1]['decision']=copy.deepcopy(bad['decision'])
        result=score(case,bad)
        self.assertFalse(result['correct'])
        self.assertIn('unallowed source',result['reason'])
        bad=copy.deepcopy(prediction);bad['observed_sources']={}
        self.assertFalse(score(case,bad)['correct'])

    def test_weak_cross_group_is_wrong(self):
        case=make_case(2,'recoverable',3)
        result=score(case,predict(case,'C'))
        self.assertTrue(result['complete'])
        self.assertFalse(result['correct'])

    def test_repeated_run_semantics_and_family_isolation(self):
        case=make_case(5,'recoverable',3)
        a=predict(case,'M');b=predict(case,'M')
        self.assertEqual(a['decision'],b['decision'])
        self.assertEqual(a['calls'],b['calls'])
        dev={c['family'] for c in cases()}
        heldout={f'synthetic-{i:02d}' for i in (6,7)}
        self.assertFalse(dev.intersection(heldout))
        from dataclasses import asdict
        for family in range(6):
            catalogs=[[asdict(a) for a in make_case(family,variant)['catalog']]
                      for variant in ('clean','recoverable','impossible','conflict')]
            self.assertTrue(all(catalog==catalogs[0] for catalog in catalogs))

    def test_mapping_and_value_counterexamples(self):
        direct=make_case(0,'recoverable',1)
        self.assertFalse(score(direct,predict(direct,'M'))['correct'])
        self.assertTrue(score(direct,predict(direct,'V'))['correct'])
        mapped=make_case(5,'recoverable',2)
        self.assertTrue(score(mapped,predict(mapped,'M'))['correct'])
        self.assertFalse(score(mapped,predict(mapped,'V'))['correct'])

    def test_all_comparability_and_three_call_read_all(self):
        case=make_case(2,'recoverable',1)
        self.assertFalse(score(case,predict(case,'All'))['applicable'])
        case=make_case(5,'recoverable',3)
        self.assertTrue(score(case,predict(case,'All'))['correct'])
