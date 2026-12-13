"""Offline tests for the synthetic energy-per-request example."""

import json
import unittest

from examples.energy_per_request import cases, make_verifier
from omniagent.integrations import make_tool


class EnergyPerRequestTests(unittest.TestCase):

    def setUp(self):
        self.check = make_tool(make_verifier())
        self.records = cases()

    def verify(self, name):
        return json.loads(
            self.check(json.dumps(self.records[name]))
        )

    def test_correct_reference(self):
        result = self.verify("correct")
        self.assertTrue(result["allowed"])
        self.assertEqual(result["code"], "MATCH")

    def test_wrong_reference_same_value(self):
        good = self.records["correct"]
        self.assertEqual(good[0]["energy"], good[1]["energy"])
        self.assertNotEqual(good[0]["ref"], good[1]["ref"])

        result = self.verify("wrong_reference")
        self.assertFalse(result["allowed"])
        self.assertEqual(
            result["code"], "CITATION_KEY_MISMATCH"
        )

    def test_missing_unit(self):
        result = self.verify("missing_unit")
        self.assertFalse(result["allowed"])
        self.assertEqual(result["code"], "MISSING_FIELD")


if __name__ == "__main__":
    unittest.main()
