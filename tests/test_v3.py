"""Bounded ordinary decimals prevent Reviewer R4 underflow and output blowup."""
import unittest
from omniagent.contracts import InputError
from omniagent.evaluate import check_untrusted
from omniagent.host import make_receipts
from omniagent.validators import normalize
from tests.helpers import bundle


class V3Boundaries(unittest.TestCase):
    def test_R4_original_underflow_is_invalid_input(self):
        d, s = bundle()
        d['evidence'][0].update(raw='1e-1000030', normalized='0')
        s['source']['records'][0]['value'] = '1e-1000030'
        with self.assertRaisesRegex(InputError, 'raw'):
            check_untrusted(d, s, expected_task=d['task'])
        with self.assertRaisesRegex(InputError, 'value'):
            make_receipts(s)

    def test_fraction_boundary_both_sides(self):
        smallest = '0.'+'0'*127+'1'
        self.assertEqual(normalize('rate',smallest,'umol/h'), (smallest,'umol/h'))
        with self.assertRaises(InputError):
            normalize('rate','0.'+'0'*128+'1','umol/h')
        self.assertNotEqual(normalize('rate',smallest,'mmol/h')[0], '0')

    def test_integer_boundary_both_sides(self):
        largest='9'*128
        self.assertEqual(normalize('rate',largest,'umol/h')[0],largest)
        for value in ['9'*129, 10**128, 10**10000]:
            with self.assertRaises(InputError):
                normalize('rate',value,'umol/h')
        with self.assertRaises(InputError):
            normalize('rate',largest,'mmol/h')

    def test_reject_nonordinary_forms_and_bad_values(self):
        for value in ['1e2','1e1000030','1e-1','NaN','Infinity','+1','-0',' 1','1 ','.1','1.','01.0',True,1.0]:
            with self.subTest(value=value), self.assertRaises(InputError):
                normalize('rate',value,'umol/h')

    def test_high_precision_conversion_remains_exact(self):
        self.assertEqual(normalize('rate','0.010000000000000000001','mmol/h'),
                         ('10.000000000000000001','umol/h'))
        self.assertEqual(normalize('rate',0,'umol/h'),('0','umol/h'))
