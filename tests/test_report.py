"""Original whole-report fixtures; no independent reviewer fixtures are used."""
import copy
import hashlib
import json
import subprocess
import sys
import unittest

from omniagent import EvidenceVerifier, Table, audit, __version__


def source(body='A,v1,72,ms\nA,v2,72,ms\n'):
    return Table(('id,version,value,unit\n'+body).encode(), 'source.csv')


def records():
    return [dict(id='A', version='v1', value='72', unit='ms', ref='1'),
            dict(id='A', version='v2', value='72', unit='ms', ref='R2')]


def verifier(src=None, **options):
    args = dict(keys=['id', 'version'], value='value', unit='unit',
                expected=[dict(id='A', version='v1'), dict(id='A', version='v2')])
    args.update(options)
    return EvidenceVerifier(source() if src is None else src, **args)


class ReportVerifier(unittest.TestCase):
    def reject(self, result, code, audited=False):
        self.assertIs(result['allowed'], False)
        self.assertEqual(result['code'], code)
        self.assertIsNone(result['output'])
        self.assertIsNone(result['report_sha'])
        self.assertEqual(result['audit'] is not None, audited)
        json.dumps(result, ensure_ascii=False, allow_nan=False)

    def test_public_version_and_compatibility_exports(self):
        from studio.tables import Table as OldTable
        from studio.batch import audit as old_audit
        self.assertEqual(__version__, '0.6.1')
        self.assertIs(Table, OldTable)
        self.assertIs(audit, old_audit)

    def test_sdk_import_and_verify_without_importing_studio(self):
        code = """
import sys
class BlockStudio:
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'studio' or fullname.startswith('studio.'):
            raise AssertionError('SDK imported studio')
sys.meta_path.insert(0, BlockStudio())
from omniagent import Table, audit, EvidenceVerifier
s=Table(b'id,value\\nA,1\\n','s.csv')
v=EvidenceVerifier(s,keys=['id'],value='value',unit=None,expected=[{'id':'A'}])
assert v.verify([{'id':'A','value':'1','ref':'1'}])['allowed']
"""
        run = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_success_reordered_records_and_fields_preserves_candidate_values(self):
        candidate = [dict(reversed(list(row.items()))) for row in reversed(records())]
        candidate[0]['value'] = '+072.00'
        result = verifier().verify(candidate)
        self.assertEqual((result['allowed'], result['code']), (True, 'MATCH'))
        self.assertEqual(result['output'], candidate)
        self.assertTrue(all(r['status'] == 'COMPLETE' for r in result['audit']['rows']))
        expected_hash = hashlib.sha256(json.dumps(candidate, ensure_ascii=False, sort_keys=True,
                        separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        self.assertEqual(result['report_sha'], expected_hash)
        self.assertEqual(result['source_sha'], source().info()['sha'])

    def test_candidate_and_returned_output_are_independent(self):
        candidate = records()
        v = verifier()
        result = v.verify(candidate)
        candidate[0]['value'] = '99'
        candidate.clear()
        self.assertEqual(result['output'][0]['value'], '72')
        result['output'][0]['value'] = 'bad'
        result['audit']['rows'][0]['reason'] = 'changed'
        self.assertTrue(v.verify(records())['allowed'])
        self.assertEqual(v.verify(records())['output'][0]['value'], '72')

    def test_host_expected_keys_and_source_are_frozen(self):
        expected = [dict(id='A', version='v1'), dict(id='A', version='v2')]
        keys = ['id', 'version']
        src = source()
        v = verifier(src, expected=expected, keys=keys)
        original_sha = src.info()['sha']
        keys.clear()
        expected[0]['version'] = 'hijacked'
        expected.clear()
        # Even reassignment of the caller's private Table storage cannot change
        # the independent verifier snapshot.
        src._rows = (('A', 'v1', '99', 'ms'),)
        src._raw = b'id,version,value,unit\nA,v1,99,ms\n'
        result = v.verify(records())
        self.assertTrue(result['allowed'])
        self.assertEqual(result['source_sha'], original_sha)

    def test_missing_duplicate_and_scope_drift_reject_whole_report(self):
        self.reject(verifier().verify([]), 'MISSING_ITEM')
        self.reject(verifier().verify(records()[:1]), 'MISSING_ITEM')
        self.reject(verifier().verify([records()[0], records()[0]]), 'DUPLICATE_ITEM')
        changed = records()
        changed[1]['version'] = 'v3'
        self.reject(verifier().verify(changed), 'OUT_OF_SCOPE')

    def test_unknown_missing_fields_and_types_are_structured_rejections(self):
        for change, code in [('extra', 'UNKNOWN_FIELD'), ('missing', 'MISSING_FIELD'),
                             ('value_type', 'INVALID_VALUE_TYPE'), ('field_type', 'INVALID_FIELDS')]:
            candidate = records()
            if change == 'extra':candidate[0]['new'] = 'x'
            elif change == 'missing':del candidate[0]['ref']
            elif change == 'value_type':candidate[0]['value'] = 72
            else:candidate[0][1] = 'x'
            with self.subTest(change=change):self.reject(verifier().verify(candidate), code)
        for candidate in (None, {}, (), 'text'):
            self.reject(verifier().verify(candidate), 'INVALID_RECORDS')
        self.reject(verifier().verify([None]), 'INVALID_RECORD')

    def test_unknown_key_markers_rejected_before_coverage(self):
        for marker in ('', 'N/A', 'unknown', 'none', '—'):
            candidate = records()
            candidate[0]['version'] = marker
            self.reject(verifier().verify(candidate), 'CLAIM_KEY_MISSING')

    def test_blank_explicit_reference_cannot_be_autofilled(self):
        for raw in ('', ' ', '\t'):
            candidate = records()
            candidate[0]['ref'] = raw
            result = verifier().verify(candidate)
            self.reject(result, 'CITATION_INVALID', audited=True)
            row = result['audit']['rows'][0]
            self.assertEqual((row['source'], row['lookup'], row['suggestion']), (None, 'MATCH', 0))

    def test_bad_or_out_of_range_reference_and_wrong_version_same_value(self):
        for raw, code in [('0','CITATION_INVALID'), ('01','CITATION_INVALID'), ('3','CITATION_INVALID'),
                          ('1e0','CITATION_INVALID'), ('2','CITATION_KEY_MISMATCH')]:
            candidate = records()
            candidate[0]['ref'] = raw
            self.reject(verifier().verify(candidate), code, audited=True)

    def test_wrong_value_unit_and_missing_measurements(self):
        for field, raw, code in [('value','73','VALUE_MISMATCH'), ('unit','s','UNIT_MISMATCH'),
                                ('value','N/A','CLAIM_VALUE_MISSING'), ('unit','','CLAIM_UNIT_MISSING')]:
            candidate = records()
            candidate[1][field] = raw
            result = verifier().verify(candidate)
            self.reject(result, code, audited=True)
            self.assertEqual(len(result['audit']['rows']), 2)
            self.assertEqual(result['audit']['rows'][0]['code'], 'MATCH')

    def test_group_conflict_and_partial_evidence_still_block(self):
        for extra, code in [('A,v1,73,ms\n','GROUP_CONFLICT'), ('A,v1,73,\n','GROUP_MEASUREMENT_MISSING'),
                            ('A,v1,,ms\n','GROUP_MEASUREMENT_MISSING'), ('A,v1,1e2,ms\n','SOURCE_VALUE_UNSUPPORTED')]:
            v = verifier(source('A,v1,72,ms\nA,v2,72,ms\n'+extra))
            self.reject(v.verify(records()), code, audited=True)

    def test_exact_long_decimal_no_float_and_no_unit_conversion(self):
        raw = '10.'+'0'*60+'1'
        src = Table(('id,value\nA,'+raw+'\n').encode(),'s.csv')
        v = EvidenceVerifier(src, keys=['id'], value='value', unit=None, expected=[{'id':'A'}])
        self.assertTrue(v.verify([dict(id='A',value=raw,ref='1')])['allowed'])
        self.reject(v.verify([dict(id='A',value='10',ref='1')]), 'VALUE_MISMATCH', audited=True)
        self.reject(v.verify([dict(id='A',value='1e1',ref='1')]), 'VALUE_MISMATCH', audited=True)

    def test_no_unit_custom_citation_text_and_unselected_columns(self):
        src = Table(b'id,result,ignored\nA,3 stars,other\n', 's.csv')
        v = EvidenceVerifier(src, keys=['id'], value='result', unit=None,
                             expected=[{'id':'A'}], citation='evidence')
        self.assertTrue(v.verify([dict(id='A',result='3 stars',evidence='R1')])['allowed'])
        candidate = dict(id='A',result='3 stars',evidence='R1',ignored='other')
        self.reject(v.verify([candidate]), 'UNKNOWN_FIELD')

    def test_invalid_host_configuration_raises_valueerror(self):
        variants = [dict(keys=[]), dict(keys='id'), dict(keys=['id','id']), dict(keys=['absent']),
                    dict(value='id'), dict(unit='version'), dict(unit='absent'), dict(citation='value'),
                    dict(citation=''), dict(expected=[]), dict(expected={}), dict(expected=[None]),
                    dict(expected=[{'id':'A'}]), dict(expected=[{'id':'A','version':'v1','extra':'x'}]),
                    dict(expected=[{'id':'A','version':1}]), dict(expected=[{'id':'A','version':'N/A'}]),
                    dict(expected=[{'id':'A','version':'v1'}]*2)]
        for options in variants:
            with self.subTest(options=options), self.assertRaises(ValueError):verifier(**options)
        with self.assertRaises(ValueError):verifier(src='not a table')

    def test_missing_source_scope_is_not_fabricated(self):
        v = verifier(expected=[dict(id='A',version='v3')])
        self.reject(v.verify([dict(id='A',version='v3',value='72',unit='ms',ref='1')]),
                    'CITATION_KEY_MISMATCH', audited=True)

    def test_candidate_size_and_invalid_unicode_reject_without_exceptions(self):
        self.reject(verifier().verify(records()*1001), 'TOO_MANY_RECORDS')
        candidate = records()
        candidate[0]['value'] = 'x'*1048577
        self.reject(verifier().verify(candidate), 'RECORDS_TOO_LARGE')
        candidate[0]['value'] = '\ud800'
        self.reject(verifier().verify(candidate), 'INVALID_ENCODING')

    def test_2000_expected_items_and_reordered_report(self):
        rows = ['id,value']+[str(i)+','+str(i) for i in range(2000)]
        src = Table(('\n'.join(rows)+'\n').encode(),'large.csv')
        v = EvidenceVerifier(src, keys=['id'],value='value',unit=None,
                             expected=[{'id':str(i)} for i in range(2000)])
        candidate = [dict(id=str(i),value=str(i),ref=str(i+1)) for i in reversed(range(2000))]
        result = v.verify(candidate)
        self.assertTrue(result['allowed'])
        self.assertEqual(result['output'], candidate)

    def test_refusal_never_changes_candidate(self):
        candidate = records()
        candidate[0]['ref'] = ''
        before = copy.deepcopy(candidate)
        verifier().verify(candidate)
        self.assertEqual(candidate, before)

    def test_csv_text_roundtrip_including_carriage_returns_and_quotes(self):
        import csv
        from io import StringIO
        for text in ('line1\rline2', 'line1\nline2', 'line1\r\nline2', 'x,"quoted"', '中文结果'):
            stream = StringIO(newline='')
            writer = csv.writer(stream)
            writer.writerows([['id','value'],['A',text]])
            v = EvidenceVerifier(Table(stream.getvalue().encode(),'s.csv'),keys=['id'],value='value',
                                 unit=None,expected=[{'id':'A'}])
            candidate = [dict(id='A',value=text,ref='1')]
            with self.subTest(text=text):
                self.assertTrue(v.verify(candidate)['allowed'])
                self.assertEqual(v.verify(candidate)['output'],candidate)

    def test_nul_and_csv_escaped_size_are_structured_rejections(self):
        candidate = records()
        candidate[0]['value'] = 'bad\x00value'
        self.reject(verifier().verify(candidate),'INVALID_TABLE_CONTENT')
        candidate[0]['value'] = '"'*600000
        self.reject(verifier().verify(candidate),'RECORDS_TOO_LARGE')

    def test_host_schema_limits_unicode_and_exact_field_collisions(self):
        for options in [dict(citation='ID'),dict(citation=' ref ' , value=' ref '),
                        dict(citation='\ud800'),dict(expected=[dict(id='A',version='\ud800')]),
                        dict(citation='bad\x00ref'),dict(expected=[dict(id='A',version='v\x00')])]:
            with self.subTest(options=repr(options)),self.assertRaises(ValueError):verifier(**options)
        names = ['k'+str(i) for i in range(31)]+['value']
        src = Table((','.join(names)+'\n'+','.join(['A']*32)+'\n').encode(),'wide.csv')
        with self.assertRaises(ValueError):
            EvidenceVerifier(src,keys=names[:-1],value='value',unit=None,
                             expected=[{key:'A' for key in names[:-1]}])

    def test_report_hash_field_order_stability_and_original_string_identity(self):
        v = verifier()
        original = records()
        shuffled = [dict(reversed(list(row.items()))) for row in original]
        self.assertEqual(v.verify(original)['report_sha'], v.verify(shuffled)['report_sha'])
        changed = copy.deepcopy(original)
        changed[0]['value'] = '+072.00'
        self.assertTrue(v.verify(changed)['allowed'])
        self.assertNotEqual(v.verify(original)['report_sha'], v.verify(changed)['report_sha'])
