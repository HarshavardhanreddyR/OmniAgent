import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from omniagent import EvidenceVerifier, Table
from omniagent.integrations import check_text, make_tool, record_once


class HostTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name)/'outbox.sqlite'
        self.v = EvidenceVerifier(
            Table(b'build,p95,unit\nv1,80,ms\nv2,80,ms\nv1,80,ms\n','data.csv'),
            keys=['build'],value='p95',unit='unit',expected=[{'build':'v1'}])
        self.good = json.dumps([dict(build='v1',p95='80',unit='ms',ref='R1')])

    def test_preflight_is_not_delivery(self):
        self.assertTrue(json.loads(make_tool(self.v)(self.good))['allowed'])
        bad = self.good.replace('R1','R2')
        self.assertEqual(record_once(self.db,'job',self.v,bad)['status'],'REVIEW')
        self.assertFalse(self.db.exists())

    def test_lost_ack_and_job_conflict(self):
        self.assertEqual(record_once(self.db,'job',self.v,self.good)['status'],'RECORDED')
        retry = record_once(self.db,'job',self.v,self.good)
        self.assertEqual(retry['status'],'REPLAY')
        self.assertIsNone(retry['output'])
        other = record_once(self.db,'job',self.v,self.good.replace('R1','R3'))
        self.assertEqual(other['status'],'JOB_CONFLICT')
        self.assertIsNone(other['output'])

    def test_ambiguous_or_wrong_payload(self):
        for s in (self.good.replace('"ref":','"ref":"R2","ref":'),None,'[]','null','{','{}'):
            with self.subTest(s=s):
                d = check_text(self.v,s)
                self.assertFalse(d['allowed'])
                self.assertIsNone(d['output'])
