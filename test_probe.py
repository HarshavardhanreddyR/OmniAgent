import unittest
from probe import run,cases
class Probe(unittest.TestCase):
    def test_exhaustive(self):
        for rows in cases():
            oracle=len({r[0] for r in rows})==1
            self.assertEqual(run(rows,[],'terminal')[0]=='COMPLETE',oracle)
            self.assertEqual(run(rows,[],'flat')[0],'COMPLETE')
    def test_conflict(self):
        self.assertEqual(run(next(cases())+[('A','rate',9)],[],'repair')[0],'INCOMPLETE')
    def test_duplicate(self):
        self.assertEqual(run(next(cases())*2,[],'terminal')[0],'COMPLETE')
    def test_null(self):
        self.assertEqual(run(next(cases())[:2]+[('A','donor',None)],[],'repair')[0],'INCOMPLETE')
    def test_budget(self):
        rows=list(cases())[1]
        actions=[('B','rate',[('B','rate',9)]),('A','donor',[('A','donor',True)])]
        self.assertEqual(run(rows,actions,'repair',0)[2],[])
        self.assertEqual(run(rows,actions,'terminal')[0],'INCOMPLETE')
        self.assertEqual(run(rows,actions,'repair'),('COMPLETE','A',[('A','donor')]))
    def test_misleading_hint(self):
        self.assertEqual(run(list(cases())[1],[('A','donor',[('B','donor',False)])],'repair')[0],'INCOMPLETE')
