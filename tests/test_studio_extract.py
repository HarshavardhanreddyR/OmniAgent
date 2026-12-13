import copy
import unittest
from studio.extract import extract


def page(rate='17',donor='None',unit='umol/g/h'):
    words=[]
    def row(y,items):
        for x,t in items:words.append(dict(text=t,x0=x,top=y,x1=x+max(8,len(t)*4),bottom=y+8))
    row(10,[(10,'Table7'),(65,'Hydrogen production')])
    row(30,[(10,'Catalyst'),(210,'Sacrificial agent'),(340,'Pt'),(430,'H2 production('+unit+')')])
    row(50,[(10,'1. MaterialZ'),(210,donor),(340,'No'),(430,rate)])
    return [dict(page=9,width=600,height=800,words=words)]


class Extraction(unittest.TestCase):
    def test_split_single_line_donor_header_starts_at_first_word(self):
        for donor,expected in [('None',False),('Ethanol',True)]:
            with self.subTest(donor=donor):
                p=page(donor=donor)
                h=next(w for w in p[0]['words'] if w['text']=='Sacrificial agent')
                h.update(text='Sacrificial',x1=255)
                p[0]['words'].append(dict(text='agent',x0=265,top=30,x1=289,bottom=38))
                c=extract(p)[0]
                self.assertEqual(c['donor_added'],expected)
                self.assertNotIn(donor,c['sample'])
                self.assertEqual(c['anchors']['donor_added']['box'][0],210)

    def test_donor_cell_can_be_indented_but_never_uses_Pt_column(self):
        p=page(donor='None')
        next(w for w in p[0]['words'] if w['text']=='None').update(x0=235,x1=255)
        self.assertIs(extract(p)[0]['donor_added'],False)
        p[0]['words']=[w for w in p[0]['words'] if w['text']!='None']
        self.assertIsNone(extract(p)[0]['donor_added'])

    def test_second_layer_agent_header_still_works(self):
        p=page();next(w for w in p[0]['words'] if w['text']=='Sacrificial agent')['text']='agent'
        p[0]['words'].append(dict(text='Sacrificial',x0=210,top=20,x1=250,bottom=28))
        self.assertIs(extract(p)[0]['donor_added'],False)

    def test_multiword_donor_keeps_cell_anchor(self):
        p=page(donor='ascorbic')
        p[0]['words'].append(dict(text='acid',x0=250,top=50,x1=270,bottom=58))
        self.assertTrue(extract(p)[0]['donor_added'])

    def test_scientific_rate_is_not_a_partial_decimal(self):
        self.assertEqual(extract(page(rate='1e3')),[])

    def test_original_number_and_condition_are_not_filled_from_example(self):
        result=extract(page())
        self.assertEqual(len(result),1)
        self.assertEqual((result[0]['rate'],result[0]['donor_added'],result[0]['unit']),('17',False,'umol/g/h'))
        self.assertEqual(result[0]['anchors']['rate']['page'],9)
        self.assertEqual(result[0]['anchors']['rate']['box'],[430,50,438,58])

    def test_value_and_condition_change_independently(self):
        c=extract(page('812','Methanol'))[0]
        self.assertEqual((c['rate'],c['donor_added']),('812',True))

    def test_missing_condition_is_unknown(self):
        p=page();p[0]['words']=[w for w in p[0]['words'] if w['text']!='None']
        c=extract(p)[0]
        self.assertIsNone(c['donor_added']);self.assertNotIn('donor_added',c['anchors'])

    def test_ambiguous_compact_mmol_is_not_silently_relabelled(self):
        c=extract(page(unit='mmolg−1h−1'))[0]
        self.assertIsNone(c['unit']);self.assertTrue(c['notes'])

    def test_explicit_millimolar_unit_keeps_value_and_scale(self):
        c=extract(page('0.017',unit='mmol/g/h'))[0]
        self.assertEqual((c['rate'],c['unit']),('0.017','mmol/g/h'))

    def test_no_implicit_light_or_false(self):
        c=extract(page(donor='unknown'))[0]
        self.assertIsNone(c['light']);self.assertIsNone(c['donor_added'])

    def test_blank_scanned_or_prose_not_assumed_to_be_table(self):
        self.assertEqual(extract([]),[])
        self.assertEqual(extract([dict(page=1,width=600,height=800,words=[])]),[])
        p=page();p[0]['words']=[w for w in p[0]['words'] if not w['text'].startswith('Table')]
        self.assertEqual(extract(p),[])

    def test_no_input_mutation(self):
        p=page();before=copy.deepcopy(p);extract(p);self.assertEqual(p,before)

    def test_explicit_light_column_never_inherits_document_default(self):
        p=page()
        p[0]['words'] += [dict(text='Light',x0=300,top=30,x1=320,bottom=38),
                           dict(text='blueLED',x0=300,top=50,x1=330,bottom=58)]
        self.assertEqual(extract(p)[0]['light'],'blueLED')

    def test_conflicting_condition_remains_unknown(self):
        p=page()
        p[0]['words'][next(i for i,w in enumerate(p[0]['words']) if w['text']=='1. MaterialZ')]['text']='1. Material in 10%ethanol'
        self.assertIsNone(extract(p)[0]['donor_added'])


def modes_page():
    words=[]
    def w(x,y,t,width=45):words.append(dict(text=t,x0=x,top=y,x1=x+width,bottom=y+8))
    w(10,5,'Table2');w(180,20,'Batch1');w(360,20,'Flow2')
    for x,t in [(10,'Entry'),(70,'Catalyst'),(150,'Time'),(230,'Production'),(320,'ContactTime'),(410,'Production')]:w(x,35,t)
    w(225,48,'umol/g/h',80);w(405,48,'mmol/g/h',80)
    for y,n in [(70,'1'),(85,'2')]:
        w(10,y,n,6);w(70,y,'Z'+n);w(150,y,'45',12);w(250,y,'1,234.5',30);w(320,y,'6',8);w(430,y,'N/A' if n=='1' else '7',25)
    w(20,110,'1Reactionconditions:H2O/CH3OH—500WXelamp;',300)
    w(20,125,'2Reactionconditions:H2O/CH3OH—250WHg-Xelamp.',300)
    return [dict(page=4,width=600,height=800,words=words)]


class BatchFlow(unittest.TestCase):
    def test_thousands_decimal_and_na_are_bound_to_their_own_cells(self):
        r=extract(modes_page());self.assertEqual(len(r),4)
        self.assertEqual([c['rate'] for c in r],['1234.5',None,'1234.5','7'])
        self.assertEqual([c['unit'] for c in r],['umol/g/h','mmol/g/h']*2)
        self.assertIsNone(r[1]['light']);self.assertNotIn('rate',r[1]['anchors'])
        self.assertEqual(r[3]['light'],'250 W hg-xe lamp')

    def test_missing_cell_never_borrows_next_row(self):
        p=modes_page();p[0]['words']=[w for w in p[0]['words'] if not (w['top']==70 and w['x0']==250)]
        r=extract(p)
        self.assertFalse(any('row 1 / batch' in c['experiment'] for c in r))

    def test_missing_footnote_does_not_guess_a_light(self):
        p=modes_page();p[0]['words']=[w for w in p[0]['words'] if not w['text'].startswith('2Reaction')]
        for c in extract(p):
            if '/ flow' in c['experiment']:self.assertIsNone(c['light'])

    def test_out_of_page_words_are_ignored(self):
        p=modes_page();expected=extract(p)
        p[0]['words'].append(dict(text='999999',x0=-1,top=70,x1=40,bottom=78))
        self.assertEqual(extract(p),expected)
