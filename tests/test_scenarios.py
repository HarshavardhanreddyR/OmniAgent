import json
import unittest
from unittest.mock import patch

from studio.review import Workspace
from studio.scenarios import CASES, ROOT, TABLES, handle
from studio.tables import Table


class Scenarios(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(CASES),27)
        self.assertEqual(sum(c['ref'] is not None for c in CASES.values()),7)
        for key in CASES:
            with self.subTest(key=key):
                raw = (ROOT/(key+'.csv')).read_bytes()
                t = Table(raw, key+'.csv')
                rows = t.info()['rows']
                v = len(rows[0])-2
                for source, hidden, budget, claim, status, calls in (
                    (0,None,0,rows[0][v],'COMPLETE',0),
                    (1,None,0,rows[1][v],'INCOMPLETE',0),
                    (0,None,0,'altered','OUTPUT_MISMATCH',0),
                    (0,v-1,0,rows[0][v],'INCOMPLETE',0),
                    (0,v-1,1,rows[0][v],'COMPLETE',1),
                ):
                    result = t.evaluate(0,source,v,v+1,hidden,budget,claim)
                    self.assertEqual((result['status'],result['calls'],result['cost']),(status,calls,calls))
                    for c in result['citations']:
                        self.assertEqual(c['raw'],rows[c['row']][c['col']])

    def test_literal_clip_and_frozen_scope(self):
        words = [dict(text=t,x0=i*30,x1=i*30+25,top=10,bottom=20)
                 for i,t in enumerate(['model','en-de','BLEU','28.4'])]
        with patch('studio.review.pages_from_bytes',return_value=[dict(page=1,width=300,height=100,words=words)]):
            w = Workspace(b'example','paper.pdf')
        row = [dict(doc=0,page=1,box=[i*30,9,i*30+26,21],text='forged') for i in range(4)]
        info = handle('capture',dict(id=w.id),json.dumps([row]),None,{w.id:w})
        self.addCleanup(TABLES.pop,info['id'])
        self.assertEqual(info['rows'],[['model','en-de','BLEU','28.4']])
        def submit(route,**data):
            return handle(route,dict(table=info['id']),json.dumps(data),None,{})
        lock = submit('lock',target=0,value_col=3,unit_col=None,hidden_col=1,budget=1)
        with self.assertRaises(ValueError):
            submit('verify',**lock,source=0,claim='28.4',target=1)
        answer = submit('verify',**lock,source=0,claim='28.4')
        self.assertEqual(answer['status'],'COMPLETE')
        for c in answer['citations']:
            self.assertEqual((c['pdf']['sha'],c['pdf']['text']),(w.docs[0].digest,c['raw']))
