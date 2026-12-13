"""Reviewer R1/R2/R3 minimal regressions; written before the v2 fix."""
import copy
import json
import unittest
from omniagent.contracts import InputError, loads, parse_bundle
from omniagent.evaluate import check_untrusted
from omniagent.host import make_receipts
from tests.helpers import bundle


class V2Regressions(unittest.TestCase):
    def test_R3_json_decimal_literals_not_collapsed(self):
        d, s = bundle()
        candidate = json.dumps(d).replace('"raw": "10"', '"raw": 10.000000000000000002')
        source = json.dumps(s).replace('"value": "10"', '"value": 10.000000000000000001')
        with self.assertRaisesRegex(InputError, 'raw'):
            loads(candidate)
        with self.assertRaisesRegex(InputError, 'value'):
            loads(source)

    def test_R3_api_float_is_rejected_before_receipt(self):
        d, s = bundle()
        d['evidence'][0]['raw'] = 10.0
        with self.assertRaisesRegex(InputError, 'raw'):
            parse_bundle(d)
        s['source']['records'][0]['value'] = 10.0
        with self.assertRaisesRegex(InputError, 'value'):
            make_receipts(s)

    def test_R3_exact_decimal_strings_roundtrip_and_mismatch(self):
        d, s = bundle()
        value = '10.000000000000000001'
        d['evidence'][0]['raw'] = d['evidence'][0]['normalized'] = value
        s['source']['records'][0]['value'] = value
        result = check_untrusted(d, s, expected_task=d['task'])
        self.assertEqual(result.status, 'COMPLETE')
        self.assertEqual(result.claims[0].normalized_value, value)
        receipt = make_receipts(s)[0]
        self.assertIn(value, receipt.input_snapshot)
        changed = copy.deepcopy(d)
        changed['evidence'][0]['raw'] = '10.000000000000000002'
        self.assertEqual(check_untrusted(changed, s, expected_task=d['task']).status, 'INCOMPLETE')
        changed_source = copy.deepcopy(s)
        changed_source['source']['records'][0]['value'] = '10.000000000000000002'
        self.assertNotEqual(receipt.output_hash, make_receipts(changed_source)[0].output_hash)

    def test_R1_omitted_known_failed_filter_does_not_make_conflict_relevant(self):
        d, s = bundle()
        d['evidence'][2]['raw'] = d['evidence'][2]['normalized'] = True
        s['source']['records'][2]['value'] = True
        counter = copy.deepcopy(s['source']['records'][0]); counter.update(locator='counter', value='11')
        s['source']['records'].append(counter)
        d['evidence'].pop()
        result = check_untrusted(d, s, expected_task=d['task'])
        self.assertEqual(result.status, 'INCOMPLETE')
        self.assertEqual(next(f.state for f in result.findings if f.field == 'donor_added'), 'FAIL')
        s['source']['records'][2]['value'] = False
        self.assertEqual(check_untrusted(d, s, expected_task=d['task']).status, 'REVIEW')

    def test_R1_uncited_host_support_cannot_complete(self):
        d, s = bundle(); d['evidence'].pop()
        result = check_untrusted(d, s, expected_task=d['task'])
        self.assertEqual(result.status, 'INCOMPLETE')
        self.assertEqual(next(f.state for f in result.findings if f.field == 'donor_added'), 'MISSING')

    def test_R2_reordering_object_members_is_semantically_equal(self):
        d, s = bundle(); expected = copy.deepcopy(d['task'])
        for name in ('scope','filters','validators','budget'):
            d['task'][name] = dict(reversed(list(d['task'][name].items())))
        d['task'] = dict(reversed(list(d['task'].items())))
        self.assertEqual(check_untrusted(d, s, expected_task=expected).status, 'COMPLETE')
        d['task']['filters'] = {}
        with self.assertRaisesRegex(InputError, 'HOST_TASK_MISMATCH'):
            check_untrusted(d, s, expected_task=expected)

    def test_R2_group_array_order_remains_strict(self):
        d, s = bundle(); expected=copy.deepcopy(d['task'])
        d['task']['group_by'].reverse()
        with self.assertRaisesRegex(InputError, 'group_by'):
            check_untrusted(d, s, expected_task=expected)
