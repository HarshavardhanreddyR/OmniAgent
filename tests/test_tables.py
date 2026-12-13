"""Generic table host contract: authored fixtures, no PDF or external services."""
import csv
import unittest
from studio.tables import Table


def table(body='A,ambient,10,mg\nA,hot,10,mg\n'):
    return Table(('sample,condition,value,unit\n'+body).encode(),'测量.csv')


def evaluate(t,**kw):
    args=dict(target=0,source=0,value_col=2,unit_col=3,hidden_col=None,budget=0,claim='10')
    args.update(kw)
    return t.evaluate(**args)


class TableParsing(unittest.TestCase):
    def test_info_preserves_data_and_bom_hash_and_returns_copies(self):
        raw=b'\xef\xbb\xbfid,value\r\nA," +001.00 "\r\n'
        t=Table(raw,'中文 空格.csv');info=t.info()
        from hashlib import sha256
        self.assertEqual(info['sha'],sha256(raw).hexdigest())
        self.assertEqual(info['columns'],['id','value'])
        self.assertEqual(info['rows'],[['A',' +001.00 ']])
        self.assertNotEqual(t.id,Table(raw,'same.csv').id)
        info['rows'][0][1]='changed'
        self.assertEqual(t.info()['rows'][0][1],' +001.00 ')

    def test_tsv_quotes_and_multiline_csv(self):
        self.assertEqual(Table('id\tvalue\nA\t-3.50\n'.encode(),'x.tsv').info()['rows'],[['A','-3.50']])
        self.assertEqual(Table(b'id,value\nA,"one\ntwo"\n','x.csv').info()['rows'][0][1],'one\ntwo')
        self.assertEqual(Table(b'id\tvalue\nA\t7\n','x.txt').info()['columns'],['id','value'])

    def test_invalid_csv_and_headers(self):
        for raw in [b'',b'id,value\n',b',value\nA,1\n',b'id,id\nA,1\n',b'ID, id \nA,1\n',
                    b'id,value\nA\n',b'id,value\nA,1,extra\n',b'id,value\nA,1\n\n',
                    b'id,value\nA,"unterminated',b'\xff\xfeA',b'id,value\nA,\x00\n']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):Table(raw,'bad.csv')

    def test_limits_and_parser_global_limit_restored(self):
        prior=csv.field_size_limit()
        raw=b'id,value\nA,'+b'x'*(1024*1024-len(b'id,value\nA,'))
        self.assertEqual(len(Table(raw,'ok.csv').info()['rows'][0][1]),len(raw)-len(b'id,value\nA,'))
        self.assertEqual(csv.field_size_limit(),prior)
        with self.assertRaises(ValueError):Table(raw+b'x','large.csv')
        self.assertEqual(len(Table(b'id,value\n'+b'A,1\n'*2000,'ok.csv').info()['rows']),2000)
        with self.assertRaises(ValueError):Table(b'id,value\n'+b'A,1\n'*2001,'large.csv')
        headers=','.join('c'+str(i) for i in range(32));values=','.join('x' for _ in range(32))
        self.assertEqual(len(Table((headers+'\n'+values).encode(),'ok.csv').info()['columns']),32)
        with self.assertRaises(ValueError):Table((headers+',extra\n'+values+',x').encode(),'bad.csv')

    def test_ambiguous_extension_and_invalid_constructor_types(self):
        with self.assertRaises(ValueError):Table(b'a,b\tc\nx,y\tz\n','unknown.dat')
        for raw,name in [('id,value\nA,1\n','x.csv'),(b'id,value\nA,1\n',''),(b'id,value\nA,1\n',None)]:
            with self.assertRaises(ValueError):Table(raw,name)
        prior=csv.field_size_limit()
        with self.assertRaises(ValueError):Table(b'id,value\nA,"broken','x.csv')
        self.assertEqual(csv.field_size_limit(),prior)


class TableEvaluation(unittest.TestCase):
    def test_multiple_domain_shapes_use_the_same_unregistered_contract(self):
        cases=[
            ('account,period,balance,currency\nledger,2026Q4,-12.50,CNY\nledger,2026Q3,-12.50,CNY\n',2,3,'-012.500'),
            ('model,split,score,unit\nmodel7,dev,0.92,ratio\nmodel7,test,0.92,ratio\n',2,3,'+0.920'),
            ('part,batch,pressure,unit\npart9,batch1,300,kPa\npart9,batch2,300,kPa\n',2,3,'300.0'),
            ('repo,commit,environment,result\napp,abc,linux,passed\napp,abc,windows,passed\n',3,None,'passed'),
        ]
        for raw,value,unit,claim in cases:
            with self.subTest(raw=raw):
                t=Table(raw.encode(),'domain.csv')
                self.assertEqual(t.evaluate(0,0,value,unit,None,0,claim)['status'],'COMPLETE')
                self.assertEqual(t.evaluate(0,1,value,unit,None,0,claim)['status'],'INCOMPLETE')

    def test_same_row_and_same_key_supported_with_exact_citations(self):
        t=table('A,ambient,10,mg\nA,ambient,+10.00,mg\n')
        r=evaluate(t,source=1,claim='0010.000')
        self.assertEqual(r['status'],'COMPLETE')
        self.assertEqual((r['calls'],r['cost']),(0,0))
        self.assertTrue(all(c['sha']==t.info()['sha'] for c in r['citations']))
        self.assertTrue(any(c['row']==1 and c['col']==2 and c['raw']=='+10.00' for c in r['citations']))

    def test_cross_condition_same_number_is_rejected_even_with_budget(self):
        for hidden,budget in [(None,0),(1,0),(1,1)]:
            r=evaluate(table(),source=1,hidden_col=hidden,budget=budget)
            self.assertEqual(r['status'],'INCOMPLETE')

    def test_hidden_condition_requires_actual_target_reread(self):
        t=table();zero=evaluate(t,hidden_col=1);one=evaluate(t,hidden_col=1,budget=1)
        self.assertEqual((zero['status'],zero['calls']),('INCOMPLETE',0))
        self.assertFalse(any(c['row']==0 and c['col']==1 for c in zero['citations']))
        self.assertEqual((one['status'],one['calls'],one['cost']),('COMPLETE',1,1))
        self.assertTrue(any(c['row']==0 and c['col']==1 and c['kind']=='reread' for c in one['citations']))
        self.assertTrue(any('重读' in event for event in one['events']))

    def test_missing_conditions_never_become_false_or_filled(self):
        for missing in ('','N/A','null','unknown','—'):
            t=table('A,'+missing+',10,mg\n')
            for budget in (0,1):
                self.assertEqual(evaluate(t,hidden_col=1,budget=budget)['status'],'INCOMPLETE')
        t=table('A,false,0,mg\n')
        self.assertEqual(evaluate(t,claim='-0')['status'],'COMPLETE')

    def test_same_key_conflicts_values_or_units_but_other_groups_do_not(self):
        for body in ['A,ambient,10,mg\nA,ambient,11,mg\n','A,ambient,10,mg\nA,ambient,10,g\n']:
            self.assertEqual(evaluate(table(body))['status'],'CONFLICT')
        self.assertEqual(evaluate(table('A,ambient,10,mg\nB,hot,11,g\nB,hot,12,g\n'))['status'],'COMPLETE')

    def test_precision_signed_values_and_no_units(self):
        t=Table(b'case,result\nA,-10.000000000000000000000000000001\n','x.csv')
        args=dict(target=0,source=0,value_col=1,unit_col=None,hidden_col=None,budget=0)
        self.assertEqual(t.evaluate(**args,claim='-10.0000000000000000000000000000010')['status'],'COMPLETE')
        self.assertEqual(t.evaluate(**args,claim='-10')['status'],'OUTPUT_MISMATCH')
        self.assertEqual(t.evaluate(**args,claim='-10.000000000000000000000000000002')['status'],'OUTPUT_MISMATCH')

    def test_text_answers_remain_exact(self):
        t=Table(b'case,result\nA,passed\n','x.csv')
        args=dict(target=0,source=0,value_col=1,unit_col=None,hidden_col=None,budget=0)
        self.assertEqual(t.evaluate(**args,claim='passed')['status'],'COMPLETE')
        for claim in ('Passed',' passed','passed '):self.assertEqual(t.evaluate(**args,claim=claim)['status'],'OUTPUT_MISMATCH')

    def test_digit_prefixed_text_is_not_partially_parsed(self):
        for text in ('3 stars','2026-Q4','10 mg detected'):
            t=Table(('case,result\nA,'+text+'\n').encode(),'x.csv')
            self.assertEqual(t.evaluate(0,0,1,None,None,0,text)['status'],'COMPLETE')
            self.assertEqual(t.evaluate(0,0,1,None,None,0,'3')['status'],'OUTPUT_MISMATCH')

    def test_unknown_same_key_countervalue_blocks_completion(self):
        t=table('A,ambient,10,mg\nA,ambient,1e1,mg\n')
        self.assertEqual(evaluate(t)['status'],'CONFLICT')

    def test_same_key_partial_measurement_blocks_and_cites_reviewer_example(self):
        t=Table(b'case,value,unit\nA,72,ms\nA,73,\n','latency.csv')
        result=t.evaluate(0,0,1,2,None,0,'72')
        self.assertEqual(result['status'],'INCOMPLETE')
        self.assertEqual((result['calls'],result['cost']),(0,0))
        cited={(c['row'],c['col'],c['raw']) for c in result['citations']}
        self.assertTrue({(1,0,'A'),(1,1,'73'),(1,2,'')}<=cited)
        for c in result['citations']:
            self.assertEqual(c['raw'],t.info()['rows'][c['row']][c['col']])
            self.assertEqual((c['sha'],c['table_id']),(t.info()['sha'],t.id))

    def test_same_key_missing_value_or_unit_markers_always_block(self):
        for marker in ('','N/A','unknown',' null ','—'):
            for value,unit in ((marker,'mg'),('10',marker),('11',marker),(marker,marker)):
                with self.subTest(value=value,unit=unit):
                    t=table('A,ambient,10,mg\nA,ambient,'+value+','+unit+'\n')
                    for budget in (0,1):
                        result=evaluate(t,hidden_col=1,budget=budget)
                        self.assertEqual(result['status'],'INCOMPLETE')
                        if budget:
                            cited={(c['row'],c['col'],c['raw']) for c in result['citations']}
                            self.assertTrue({(1,2,value),(1,3,unit)}<=cited)

    def test_partial_other_keys_do_not_pollute_complete_group(self):
        t=table('A,ambient,10,mg\nB,ambient,11,\nA,hot,,mg\nA,N/A,,\n')
        self.assertEqual(evaluate(t)['status'],'COMPLETE')
        self.assertEqual(evaluate(table('A,ambient,10,mg\nA,ambient,+10.00,mg\n'))['status'],'COMPLETE')

    def test_missing_same_key_value_blocks_without_unit_column(self):
        t=Table(b'case,value\nA,72\nA,N/A\n','x.csv')
        result=t.evaluate(0,0,1,None,None,0,'72')
        self.assertEqual(result['status'],'INCOMPLETE')
        self.assertIn((1,1,'N/A'),{(c['row'],c['col'],c['raw']) for c in result['citations']})
        complete=Table(b'case,value\nA,72\nA,072.00\n','x.csv')
        self.assertEqual(complete.evaluate(0,0,1,None,None,0,'72')['status'],'COMPLETE')

    def test_large_budget_still_only_rereads_once_and_all_results_are_json(self):
        import json
        r=evaluate(table(),hidden_col=1,budget=100)
        self.assertEqual((r['calls'],r['cost']),(1,1))
        json.dumps(r,ensure_ascii=False,allow_nan=False)
        self.assertEqual({r['status']}-{'COMPLETE','INCOMPLETE','OUTPUT_MISMATCH','CONFLICT'},set())

    def test_signed_precision_bounds_and_no_silent_rounding(self):
        value='-'+'9'*128+'.'+'1'*128
        t=Table(('case,result\nA,'+value+'\n').encode(),'x.csv')
        self.assertEqual(t.evaluate(0,0,1,None,None,0,value)['status'],'COMPLETE')
        self.assertEqual(t.evaluate(0,0,1,None,None,0,value[:-1]+'2')['status'],'OUTPUT_MISMATCH')
        for invalid in ('9'*129,'0.'+'1'*129,'+NaN','-Infinity','−3'):
            t=Table(('case,result\nA,'+invalid+'\n').encode(),'x.csv')
            self.assertEqual(t.evaluate(0,0,1,None,None,0,invalid)['status'],'INCOMPLETE')

    def test_citations_reconstruct_actual_cells_for_all_business_states(self):
        variants=[(table(),dict()),(table(),dict(source=1)),(table(),dict(claim='20')),
                  (table('A,ambient,10,mg\nA,ambient,11,mg\n'),dict())]
        self.assertEqual({evaluate(t,**args)['status'] for t,args in variants},
                         {'COMPLETE','INCOMPLETE','OUTPUT_MISMATCH','CONFLICT'})
        for t,args in variants:
            info=t.info()
            for c in evaluate(t,**args)['citations']:
                self.assertEqual(c['raw'],info['rows'][c['row']][c['col']])
                self.assertEqual(c['column'],info['columns'][c['col']])
                self.assertEqual((c['table_id'],c['sha']),(info['id'],info['sha']))

    def test_identity_strings_are_not_numerically_or_whitespace_coerced(self):
        t=table('A,0,10,mg\nA,false,10,mg\nA, 0,10,mg\n')
        self.assertEqual(evaluate(t,source=1)['status'],'INCOMPLETE')
        self.assertEqual(evaluate(t,source=2)['status'],'INCOMPLETE')

    def test_scientific_nonfinite_and_partial_tokens_not_numeric_equivalence(self):
        for value in ('1e3','1E-9','NaN','Infinity','1,000','1.0e+2'):
            t=Table(('case,result\nA,"'+value+'"\n').encode(),'x.csv')
            self.assertEqual(t.evaluate(0,0,1,None,None,0,value)['status'],'INCOMPLETE')
        self.assertEqual(evaluate(table(),claim='1e1')['status'],'OUTPUT_MISMATCH')

    def test_units_are_not_converted_and_missing_measurement_is_incomplete(self):
        self.assertEqual(evaluate(table('A,ambient,,mg\n'))['status'],'INCOMPLETE')
        self.assertEqual(evaluate(table('A,ambient,10,\n'))['status'],'INCOMPLETE')
        self.assertEqual(evaluate(table(),claim='0.01')['status'],'OUTPUT_MISMATCH')

    def test_input_types_ranges_and_required_identity(self):
        for change in [dict(target=True),dict(source=-1),dict(value_col=4),dict(unit_col=2),
                       dict(hidden_col=2),dict(hidden_col=3),dict(budget=-1),dict(budget=True),dict(claim=10)]:
            with self.subTest(change=change),self.assertRaises(ValueError):evaluate(table(),**change)
        with self.assertRaises(ValueError):Table(b'value,unit\n1,mg\n','x.csv').evaluate(0,0,0,1,None,0,'1')
