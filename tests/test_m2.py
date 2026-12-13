import copy
from dataclasses import asdict, replace
import json
import subprocess
import sys
import unittest

from omniagent.contracts import InputError, loads, parse_bundle
from omniagent.evaluate import check, check_untrusted
from omniagent.host import make_receipts
from tests.helpers import bundle


class M2Replay(unittest.TestCase):
    def test_host_freezes_task_against_candidate_weakening(self):
        d, s = bundle()
        expected = parse_bundle(d).task
        self.assertEqual(check_untrusted(d, s, expected_task=expected).status, 'COMPLETE')
        d['task']['filters'] = {}
        with self.assertRaisesRegex(InputError, 'HOST_TASK_MISMATCH'):
            check_untrusted(d, s, expected_task=expected)
        with self.assertRaisesRegex(InputError, 'required'):
            check_untrusted(d, s, expected_task=None)

    def test_duplicate_values_and_convertible_units(self):
        d, s = bundle()
        e = copy.deepcopy(d['evidence'][0]); e['eid'] = 'duplicate'
        d['evidence'].append(e)
        self.assertEqual(check(d, s).status, 'COMPLETE')
        d['evidence'][0].update(raw='0.01', normalized='10', unit='mmol/h')
        s['source']['records'][0].update(value='0.01', unit='mmol/h')
        self.assertEqual(check(d, s).status, 'COMPLETE')

    def test_mass_units_are_separate(self):
        d, s = bundle()
        d['evidence'][0].update(raw='0.028', normalized='28', unit='mmol/g/h')
        s['source']['records'][0].update(value='0.028', unit='mmol/g/h')
        result = check(d, s)
        self.assertEqual(result.status, 'COMPLETE')
        self.assertEqual(result.claims[0].unit, 'umol/g/h')

    def test_invalid_unit(self):
        d, s = bundle()
        d['evidence'][0]['unit'] = s['source']['records'][0]['unit'] = 'kg'
        self.assertEqual(check(d, s).status, 'INCOMPLETE')

    def test_withdrawal(self):
        d, s = bundle()
        d['evidence'][0]['status'] = s['source']['records'][0]['status'] = 'withdrawn'
        self.assertEqual(check(d, s).status, 'INCOMPLETE')

    def test_missing_reference(self):
        d, s = bundle()
        d['evidence'][0]['locator'] = 'absent'
        self.assertEqual(check(d, s).status, 'INCOMPLETE')

    def test_binding_must_have_source_and_match_record(self):
        for field, value in [('receipt_id', 'missing'), ('locator', 'absent')]:
            d, s = bundle()
            d['bindings'][0][field] = value
            self.assertEqual(check(d, s).status, 'INCOMPLETE')
        d, s = bundle()
        d['bindings'][0]['group']['experiment'] = 'B'
        self.assertEqual(check(d, s).status, 'INCOMPLETE')

    def test_candidate_cannot_change_source_value_or_status(self):
        d, s = bundle()
        d['evidence'][0]['raw'] = d['evidence'][0]['normalized'] = '100'
        self.assertEqual(check(d, s).status, 'INCOMPLETE')
        d, s = bundle()
        s['source']['records'][0]['status'] = 'withdrawn'
        self.assertEqual(check(d, s).status, 'INCOMPLETE')

    def test_host_conflict_even_if_candidate_omits_counterevidence(self):
        d, s = bundle()
        row = copy.deepcopy(s['source']['records'][0])
        row.update(locator='other/rate', value='20')
        s['source']['records'].append(row)
        self.assertEqual(check(d, s).status, 'REVIEW')

    def test_unrelated_conflict(self):
        d, s = bundle()
        for i, value in enumerate(['20', '30']):
            row = copy.deepcopy(s['source']['records'][0])
            row.update(locator=f'B/{i}', experiment='B', value=value)
            s['source']['records'].append(row)
        self.assertEqual(check(d, s).status, 'COMPLETE')

    def test_dimension_conflict(self):
        d, s = bundle()
        row = copy.deepcopy(s['source']['records'][0])
        row.update(locator='mass-rate', unit='umol/g/h')
        s['source']['records'].append(row)
        self.assertEqual(check(d, s).status, 'REVIEW')

    def test_unknown_missing_and_false_distinct(self):
        d, s = bundle()
        d['evidence'][2]['raw'] = d['evidence'][2]['normalized'] = None
        s['source']['records'][2]['value'] = None
        result = check(d, s)
        self.assertEqual(result.status, 'INCOMPLETE')
        self.assertIn('UNKNOWN', [f.state for f in result.findings])
        d['evidence'].pop()
        self.assertIn('MISSING', [f.state for f in check(d, s).findings])

    def test_receipt_tampering_and_loss(self):
        d, s = bundle()
        r = make_receipts(s)[0]
        for change in [dict(exit_status=1), dict(output_hash='0'*64), dict(input_snapshot='{}'),
                       dict(source_revision='old'), dict(args_hash='wrong'), dict(tool='fake')]:
            with self.subTest(change=change):
                self.assertEqual(check(d, s, receipts=(replace(r, **change),)).status, 'INCOMPLETE')
        self.assertEqual(check(d, s, receipts=()).status, 'INCOMPLETE')
        with self.assertRaisesRegex(InputError, 'receipt_id'):
            check(d, s, receipts=(r, r))

    def test_proposed_answer_tampering(self):
        d, s = bundle()
        good = check(d, s)
        d['proposed_claims'] = [asdict(c) for c in good.claims]
        for c in d['proposed_claims']:
            c['eids'] = list(c['eids'])
        self.assertEqual(check(d, s).status, 'COMPLETE')
        for field, value in [('normalized_value', '100'), ('unit', 'mmol/h'),
                             ('eids', ['bogus']), ('transform_id', 'fake')]:
            bad = copy.deepcopy(d)
            bad['proposed_claims'][0][field] = value
            result = check(bad, s)
            self.assertEqual(result.status, 'OUTPUT_MISMATCH')
            self.assertEqual(result.claims, ())

    def test_no_self_reported_receipts_or_sources(self):
        for field in ('receipts', 'sources'):
            d, s = bundle()
            d[field] = s
            with self.assertRaisesRegex(InputError, field):
                check(d, s)

    def test_source_version_is_separate_and_required(self):
        d, s = bundle()
        self.assertEqual(check(d, s).status, 'COMPLETE')
        del s['source']['source_revision']
        with self.assertRaisesRegex(InputError, 'source_revision'):
            check(d, s)

    def test_cross_source_same_group_and_missing_artifact(self):
        d, s = bundle()
        other = copy.deepcopy(s['source'])
        other['source_revision'] = 'body-v7'
        other['records'] = [other['records'][1]]
        s['source']['records'].pop(1)
        s['body'] = other
        d['evidence'][1]['receipt_id'] = d['bindings'][1]['receipt_id'] = 'body'
        result = check(d, s)
        self.assertEqual(result.status, 'COMPLETE')
        self.assertEqual({c.source_revision for c in result.citations}, {'body-v7', 'SI-v2'})
        del s['body']
        self.assertEqual(check(d, s).status, 'INCOMPLETE')

    def test_all_public_parsed_contracts_are_immutable(self):
        d, s = bundle()
        parsed = parse_bundle(d)
        result = check(d, s)
        objects = [parsed.task, parsed.evidence[0], parsed.bindings[0],
                   make_receipts(s)[0], result.findings[0], result, result.claims[0], result.citations[0]]
        for instance in objects:
            key = next(iter(instance.__dataclass_fields__))
            with self.assertRaises((AttributeError, TypeError)):
                setattr(instance, key, 'changed')

    def test_candidate_receipt_same_id_cannot_override_host(self):
        d, s = bundle()
        r = make_receipts(s)[0]
        del s['source']
        self.assertEqual(check(d, s, receipts=(r,)).status, 'INCOMPLETE')

    def test_same_value_wrong_group_citation_rejected(self):
        d, s = bundle()
        good = check(d, s)
        other = copy.deepcopy(s['source']['records'][0])
        other.update(locator='B/rate', experiment='B')
        s['source']['records'].append(other)
        e = copy.deepcopy(d['evidence'][0]); e.update(eid='eB', locator='B/rate', binding_ids=['bB'])
        b = copy.deepcopy(d['bindings'][0]); b.update(bid='bB', locator='B/rate'); b['group']['experiment']='B'
        d['evidence'].append(e); d['bindings'].append(b)
        d['proposed_claims'] = [dict(asdict(c), eids=list(c.eids)) for c in good.claims]
        d['proposed_claims'][0]['eids'] = ['eB']
        self.assertEqual(check(d, s).status, 'OUTPUT_MISMATCH')

    def test_scope_isolation(self):
        for key, value in [('paper', 'P2'), ('revision', 'v2'), ('sample', 'Y'), ('experiment', 'B')]:
            d, s = bundle()
            other = copy.deepcopy(s['source'])
            other['records'] = [other['records'][2]]
            s['source']['records'].pop()
            if key in ('paper', 'revision'):
                other[key] = value
            else:
                other['records'][0][key] = value
            s['other'] = other
            d['evidence'][2]['receipt_id'] = 'other'
            d['bindings'][2]['receipt_id'] = 'other'
            d['bindings'][2]['group'][key] = value
            self.assertEqual(check(d, s).status, 'INCOMPLETE')

    def test_strict_json(self):
        for raw in ['{"a":1,"a":2}', '{"nested":{"x":0,"x":1}}', '{"a":NaN}']:
            with self.assertRaises(InputError):
                loads(raw)

    def test_empty_and_zero_budget(self):
        d, s = bundle()
        d['task']['budget']['calls'] = 0
        self.assertEqual(check(d, s).status, 'COMPLETE')
        d['bindings'] = []; d['evidence'] = []
        self.assertEqual(check(d, s).status, 'INCOMPLETE')

    def test_cli(self):
        for name, status, code in [('task.json', 'COMPLETE', 0), ('reject.json', 'INCOMPLETE', 1),
                                    ('conflict.json', 'REVIEW', 2), ('invalid.json', 'INVALID_INPUT', 3)]:
            proc = subprocess.run([sys.executable, '-m', 'omniagent', 'check',
                                   'examples/research/'+name, '--sources',
                                   'examples/research/'+('conflict_sources' if status == 'REVIEW' else 'sources')],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, code, proc.stderr+proc.stdout)
            self.assertEqual(json.loads(proc.stdout)['status'], status)
        proc = subprocess.run([sys.executable, '-m', 'omniagent', 'check', 'examples/research/task.json',
                               '--sources', 'examples/does-not-exist'], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 4)
        self.assertEqual(json.loads(proc.stdout)['status'], 'ERROR')
