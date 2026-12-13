import unittest
from pathlib import Path
import os
from copy import deepcopy
from studio.pdf import pages_from_bytes, locate, render
from studio.review import Workspace
from unittest.mock import patch

DATA = Path(os.environ.get("OA_PDF_DIR","demo-data"))

class DocumentTests(unittest.TestCase):
    def test_bad_input(self):
        with self.assertRaises(ValueError):
            pages_from_bytes(b"not a pdf")

    def test_find(self):
        words = [dict(text=t,x0=i*24,x1=i*24+20,top=18,bottom=24) for i,t in enumerate(["Solar","simulator","1.5"])]
        pages = [dict(page=1,width=300,height=400,words=words)]
        self.assertEqual(locate(pages,"solar simulator")[0]["box"],[0,18,44,24])
        self.assertFalse(locate(pages,"zzz"))

    @staticmethod
    def manual(raw, rate):
        words=[dict(text=t,x0=10,x1=50,top=10+i*20,bottom=20+i*20)
               for i,t in enumerate((raw,"Xe","None"))]
        pages=[dict(page=1,width=300,height=400,words=words)]
        with patch("studio.review.pages_from_bytes",return_value=pages):
            work=Workspace(b"test","test.pdf")
        rec=dict(rate=rate,sample="Alpha",experiment="Test",light="Xe",
                 unit="mmol/g/h",donor_added=False,
                 anchors={k:dict(doc=0,page=1,box=[8,9+i*20,51,21+i*20]) for i,k in
                          enumerate(("rate","light","donor_added"))})
        rid=work.confirm(rec)["id"]
        return work.evaluate(rid,"same",0)["decision"]

    def test_no_partial_number(self):
        for value,fragment in [('1e3','3'),('1E+3','1'),('-3','3'),('0.028','28'),
                               ('2,500','500'),('1 × 10⁴','1'),('1e-3','1'),('2.3E10','10')]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.manual(value,fragment)

    def test_split_exponents(self):
        for parts in (["1","e3"],["1","e","3"],["1","×","10","3"],["3","±","1"],["-","3"]):
            words=[dict(text=t,x0=10+i*10,x1=17+i*10,top=10,bottom=20) for i,t in enumerate(parts)]
            with patch("studio.review.pages_from_bytes",return_value=[dict(page=1,width=200,height=100,words=words)]):
                work=Workspace(b"test","example.pdf")
            for i,t in enumerate(parts):
                if not t[-1].isdigit():
                    continue
                a=dict(doc=0,page=1,box=[9+i*10,9,18+i*10,21])
                rec=dict(rate=t.strip("e"),sample="A",experiment="B",light=None,unit="mmol/g/h",
                         donor_added=None,anchors={"rate":a})
                with self.subTest(parts=parts,i=i), self.assertRaises(ValueError):
                    work.confirm(rec)

    def test_converted_rate(self):
        d=self.manual("0.028","0.028")
        self.assertEqual(d["status"],"COMPLETE")
        self.assertEqual(d["claims"][0]["normalized_value"],"28")
        self.assertEqual(d["citations"][0]["raw"],"0.028")

@unittest.skipUnless((DATA/"kutorglo.pdf").exists(),"Set OA_PDF_DIR to run PDF integration tests")
class PdfFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Workspace((DATA/"kutorglo.pdf").read_bytes(),"paper.pdf",demo=True)
        cls.first,cls.other = cls.work.rows[:2]

    def test_anchors(self):
        self.assertEqual(len(self.work.docs[0].pages),15)
        self.assertEqual(self.first["anchors"]["rate"]["page"],12)
        self.assertEqual(self.first["anchors"]["light"]["page"],3)
        self.assertEqual(self.work.snippet(self.first["anchors"]["rate"]),"28")
        self.assertTrue(render(self.work.docs[0].raw,12).startswith(bytes.fromhex('89504e47')))

    def test_check(self):
        def decide(mode,budget=0,rate=None):
            return self.work.evaluate(self.first["id"],mode,budget,self.other["id"],rate,False)
        self.assertEqual(decide("same")["decision"]["status"],"COMPLETE")
        self.assertEqual(decide("mixed")["decision"]["status"],"INCOMPLETE")
        self.assertEqual(decide("same",rate="335")["decision"]["status"],"OUTPUT_MISMATCH")
        self.assertEqual(decide("gap",0)["decision"]["status"],"INCOMPLETE")
        result=decide("gap",1)
        self.assertEqual(result["decision"]["status"],"COMPLETE")
        self.assertEqual(result["calls"],1)
        self.assertEqual(result["opened"][0]["page"],3)

    def test_unknown_and_manual_review(self):
        auto = self.work.rows[2]
        self.assertIsNone(auto["unit"])
        with self.assertRaises(ValueError):
            self.work.evaluate(auto["id"], "same", 0)
        draft = deepcopy(auto)
        draft.pop("id")
        draft.update(experiment="manual-unknown",unit="umol/g/h",donor_added=None)
        rec = self.work.confirm(draft)
        self.assertNotIn("donor_added",rec["anchors"])
        result = self.work.evaluate(rec["id"],"same",0)
        self.assertEqual(result["decision"]["status"],"INCOMPLETE")
        self.assertFalse(result["decision"]["claims"])

    def test_wrong_number_and_page_rejected(self):
        draft=deepcopy(self.work.rows[2])
        draft.update(rate="8",unit="umol/g/h")
        with self.assertRaisesRegex(ValueError,"完整数字"):
            self.work.confirm(draft)
        draft.update(rate="28")
        draft["anchors"]["rate"]["page"]=0
        with self.assertRaisesRegex(ValueError,"页码"):
            self.work.confirm(draft)

    def test_gap_is_retrieved_only_after_reservation(self):
        import json
        zero=self.work.evaluate(self.first["id"],"gap",0)
        self.assertFalse(zero["opened"])
        self.assertEqual(zero["calls"],0)
        self.assertNotIn("solar simulator",json.dumps(zero))
        one=self.work.evaluate(self.first["id"],"gap",1)
        events=[e["event"] for e in one["events"]]
        self.assertLess(events.index("reserve"),events.index("tool_result"))
        self.assertNotIn("solar simulator",json.dumps(one["events"][0]))
        self.assertIn("solar simulator",json.dumps(one["events"][events.index("tool_result")]))
        self.assertEqual(one["cost"],1)

    def test_task_and_document_identity(self):
        self.assertEqual(self.work.evaluate(self.other["id"],"same",0,donor=False)["decision"]["status"],"INCOMPLETE")
        self.assertEqual(self.work.evaluate(self.other["id"],"same",0,donor=True)["decision"]["status"],"COMPLETE")
        with self.assertRaises(ValueError):
            self.work.evaluate(self.first["id"],"gap",True)
        with self.assertRaises(ValueError):
            self.work.add_si(self.work.docs[0].raw,"renamed.pdf")
