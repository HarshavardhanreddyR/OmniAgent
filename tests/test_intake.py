import importlib.util
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from omniagent.intake import read_file
from omniagent.claims import extract_claims, review, local_candidates, suggest

EXAMPLE = """Model,Release,Dataset,Accuracy,Unit
Model A,v1,测试集,91,%
Model A,v2,测试集,91,%
Model B,v1,测试集,89,%
Model A,v1,验证集,94,%
"""


class InputTests(unittest.TestCase):
    def test_tabs_and_blank_lines(self):
        d = read_file(b'm\tv\n\nA\t1\n','input.tsv')[0]
        self.assertEqual(d['lines'],[3])
        self.assertEqual(d['rows'],[['A','1']])

    def test_multiline_start(self):
        d=read_file(b'x,y\n1,"a\nb"\n2,c\n','test.csv')[0]
        self.assertEqual(d['lines'],[2,4])

    def test_invalid_files(self):
        for raw, name in [(b'a,A\nv,1','f.csv'),(b'a,b\nv,1,x','f.csv'),
                          (b'{"a":1,"a":2}','f.json'),(b'[]','f.json'),(b'abc','a.bin')]:
            with self.assertRaises(ValueError):
                read_file(raw,name)

    def test_precise_json(self):
        s=b'{"model":"A","accuracy":0.123456789123456789}'
        for raw,name in [(s,'a.jsonl'),(b'['+s+b']','a.json')]:
            self.assertEqual(read_file(raw,name)[0]['rows'][0][1],'0.123456789123456789')

    def test_markdown(self):
        docs=read_file(b'# Test\n|M|v|\n|---|---|\n|A|1|\n','README.md')
        self.assertIn('# Test',docs[0]['text'])
        self.assertEqual(docs[1]['lines'],[4])

    def test_database_snapshot(self):
        db=sqlite3.connect(':memory:')
        try:
            db.executescript("create table samples(m,v);insert into samples values('A',1);")
            d=read_file(db.serialize(),'a.sqlite3')[0]
            self.assertEqual((d['sheet'],d['rows']),('samples',[['A','1']]))
        finally:
            db.close()

    @unittest.skipUnless(importlib.util.find_spec('openpyxl'),'install studio extra')
    def test_workbook(self):
        import openpyxl
        wb=openpyxl.Workbook()
        ws=wb.create_sheet('Sheet2')
        ws.append(['m','acc'])
        ws.append([])
        ws.append(['A',.91])
        ws['B3'].number_format='0%'
        stream=BytesIO()
        wb.save(stream)
        d=read_file(stream.getvalue(),'a.xlsx')[0]
        self.assertEqual((d['sheet'],d['lines'],d['rows']),('Sheet2',[3],[['A','91%']]))
        ws['B3']='=2+2'
        stream=BytesIO()
        wb.save(stream)
        with self.assertRaises(ValueError):
            read_file(stream.getvalue(),'a.xlsx')

    @unittest.skipUnless(importlib.util.find_spec('docx'),'install studio extra')
    def test_docx(self):
        import docx
        f=docx.Document()
        f.add_paragraph('Model A v1')
        table=f.add_table(rows=2,cols=2)
        for r,values in zip(table.rows,[['M','Value'],['A','2']]):
            for c,x in zip(r.cells,values):
                c.text=x
        s=BytesIO()
        f.save(s)
        parts=read_file(s.getvalue(),'a.docx')
        self.assertEqual(parts[0]['text'],'Model A v1')
        self.assertEqual(parts[1]['rows'],[['A','2']])


class ClaimsTests(unittest.TestCase):
    def setUp(self):
        self.src=read_file(EXAMPLE.encode(),'m.csv')[0]

    def codes(self,text):
        x=extract_claims(self.src,text)
        return [r['code'] for r in review(self.src,x['rule'],x['candidates'])]

    def test_original_review(self):
        self.assertEqual(self.codes('在测试集上，Model A v1 达到了 91% 的准确率，优于 Model B v1 的 89%。在验证集上，Model A 的结果进一步提高至 94%。'),['SUPPORTED','SUPPORTED','CLAIM_KEY_MISSING'])

    def test_strict_reference(self):
        for suffix,code in [(' [R1]','MATCH'),(' [R2]','CITATION_KEY_MISMATCH'),
                            (' [R999]','CITATION_INVALID'),(' []','CITATION_INVALID'),('','SUPPORTED')]:
            self.assertEqual(self.codes('Model A v1 测试集 91%'+suffix),[code])

    def test_ambiguous_and_unknown(self):
        self.assertEqual(self.codes('Model A v1 测试集 91% 和 95% [R2]'),[])
        self.assertEqual(self.codes('Model A v3 测试集 91% [R1]'),['CLAIM_KEY_MISSING'])
        self.assertEqual(self.codes('Model A v1 测试集 90% [R1]'),['VALUE_MISMATCH'])
        self.assertEqual(self.codes('Model A v1 测试集 91 [R1]'),['CLAIM_UNIT_MISSING'])

    def test_templates(self):
        for t in json.loads((Path(__file__).parents[1]/'studio/static/templates.json').read_text('utf8')):
            self.src=t
            self.assertEqual(self.codes(t['report']),['CITATION_KEY_MISMATCH','MATCH'])
            self.assertEqual(self.codes(t['corrected']),['MATCH','MATCH'])

    def test_model_suggestion_cannot_decide(self):
        s='Model A v1 测试集 91% [R2]'
        with patch('omniagent.claims.urlopen') as request:
            candidate={'line':1,'cells':self.src['rows'][0],'text':s,'ref':'R1'}
            request.return_value.__enter__.return_value=BytesIO(json.dumps({'choices':[{'message':{'content':json.dumps([candidate])}}]}).encode())
            result=local_candidates(self.src,s,suggest(self.src),'ollama','example')
        self.assertEqual(review(self.src,result['rule'],result['candidates'])[0]['code'],'CITATION_KEY_MISMATCH')

    def test_non_equality_is_never_a_verified_point(self):
        for word in ('不是','不等于','没有达到','不足','略低于','大于','至多','≥','约为','<','is not','under','more than'):
            self.assertEqual(self.codes(f'Model A v1 测试集 {word} 91% [R1]'),['SEMANTIC_REVIEW'],word)
        for text in ['Model A v1 在非测试集的准确率为 91% [R1]','Model A v1 测试集召回率为 91% [R1]','在非测试集上，Model A v1 为 91% [R1]']:
            self.assertEqual(self.codes(text),['SEMANTIC_REVIEW'])

    def test_unit_substring(self):
        self.src=read_file(b'api,value,unit\nsearch,82,s\n','t.csv')[0]
        self.assertNotEqual(self.codes('search 82 ms [R1]'),['MATCH'])

    def test_no_guessing_ranges_goals_or_qualifiers(self):
        for phrase in ('准确率为 91-95%','准确率为 91–95%','91 至 95%','目标准确率为 91%',
                       '91% 置信区间','准确率的期望值为 91%','91% confidence interval','target accuracy is 91%'):
            codes = self.codes(f'Model A v1 在测试集的{phrase} [R1]。')
            self.assertNotIn('MATCH',codes,phrase)
            self.assertNotIn('SUPPORTED',codes,phrase)

    def test_no_reference_still_requires_point_semantics(self):
        for phrase in ('错误率为','准确率提高了','预测准确率为','ranking'):
            text='Model A v1 在测试集的'+phrase+' 91%。'
            self.assertEqual(self.codes(text), ['SEMANTIC_REVIEW'])
        self.assertEqual(self.codes('Model A v1 在测试集的准确率为 91%。'),['SUPPORTED'])
