"""Authored cross-table fixtures; no network, product source or PDF mutation."""
import csv
from io import StringIO
import json
import time
import unittest

from studio.batch import audit
from studio.tables import Table


def make(rows, header=('id', 'version', 'value', 'unit', 'ref'), name='data.csv'):
    stream = StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerow(header)
    writer.writerows(rows)
    return Table(stream.getvalue().encode('utf-8'), name)


def check(src, ans, **options):
    args = dict(keys=[[0, 0], [1, 1]], value=[2, 2], unit=[3, 3])
    args.update(options)
    return audit(src, ans, **args)


class BatchAudit(unittest.TestCase):
    def test_mixed_blank_references_report_independent_lookup_and_witnesses(self):
        source = make([['A','v1','10','ms',''], ['B','v1','10','ms',''],
                       ['B','v1','11','ms',''], ['C','v1','10','ms',''],
                       ['C','v1','73','','']])
        claims = make([['B','v1','10','ms',''], ['Z','v1','10','ms','   '],
                       ['A','v1','10','ms',' '], ['C','v1','10','ms',''],
                       ['A','v1','12','ms',''], ['A','v1','10','s',' '],
                       ['A','v1','10','ms','1'], ['A','v1','10','ms','bad'],
                       ['A','v1','10','ms','99']])
        report = check(source, claims, citation=4)
        expected = ['GROUP_CONFLICT','KEY_NOT_FOUND','MATCH','MEASUREMENT_MISSING',
                    'VALUE_MISMATCH','UNIT_MISMATCH']
        for i, lookup in enumerate(expected):
            row = report['rows'][i]
            self.assertEqual((row['status'],row['code'],row['source']), ('INCOMPLETE','CITATION_INVALID',None))
            self.assertEqual(row['lookup'], lookup)
            self.assertIn('引用缺失',row['reason'])
            self.assertIn('独立查询',row['reason'])
            self.assertEqual(row['suggestion'],0 if lookup == 'MATCH' else None)
        self.assertEqual(report['rows'][0]['evidence_rows'],[1,2])
        self.assertEqual(report['rows'][1]['evidence_rows'],[])
        self.assertEqual(report['rows'][3]['evidence_rows'],[3,4])
        self.assertEqual(report['rows'][6]['code'],'MATCH')
        for i in (6,7,8):
            self.assertIsNone(report['rows'][i]['lookup'])
        for cells in report['evidence'].values():
            for cell in cells:
                self.assertEqual(cell['raw'],source.info()['rows'][cell['row']][cell['col']])
                self.assertEqual(cell['sha'],source.info()['sha'])

    def test_blank_lookup_covers_missing_claims_and_unsupported_source(self):
        source = make([['A','v1','1e1','ms',''],['B','v1','10','ms','']])
        claims = make([['A','v1','10','ms',''], ['B','N/A','10','ms',''],
                       ['B','v1','N/A','ms',' '], ['B','v1','10','N/A','\t']])
        rows = check(source,claims,citation=4)['rows']
        self.assertEqual([r['lookup'] for r in rows], ['SOURCE_VALUE_UNSUPPORTED','CLAIM_KEY_MISSING',
                                                      'CLAIM_VALUE_MISSING','CLAIM_UNIT_MISSING'])
        self.assertTrue(all((r['status'],r['code'],r['source'],r['suggestion']) ==
                            ('INCOMPLETE','CITATION_INVALID',None,None) for r in rows))

    def test_blank_override_retains_original_and_uses_existing_validation(self):
        claims = self.answer(version='v2',ref='  ')
        corrected = check(self.src,claims,citation=4,overrides={'0':1})['rows'][0]
        self.assertEqual((corrected['code'],corrected['source']),('MATCH',1))
        self.assertEqual((corrected['original_citation'],corrected['original_source']),('  ',None))
        self.assertEqual(corrected['override'],{'from':None,'to':1})
        self.assertIsNone(corrected['lookup'])
        rejected = check(self.src,claims,citation=4,overrides={'0':0})['rows'][0]
        self.assertEqual(rejected['code'],'CITATION_KEY_MISMATCH')

    def setUp(self):
        self.src = make([['A', 'v1', '10', 'ms', 'ignored'], ['A', 'v2', '10', 'ms', 'other']])

    def answer(self, version='v1', value='10', unit='ms', ref='1'):
        return make([['A', version, value, unit, ref]])

    def test_auto_match_multiple_keys_and_ignore_unselected_fields(self):
        result = check(self.src, self.answer(version='v2', ref='garbage'))
        self.assertEqual(result['rows'][0]['status'], 'COMPLETE')
        self.assertEqual(result['rows'][0]['source'], 1)
        self.assertEqual(result['rows'][0]['suggestion'], 1)
        self.assertNotIn(4, [c['col'] for c in result['evidence']['1']])

    def test_reordered_mappings_and_no_units_text_result(self):
        source = make([['passed', 'release', 'A']], ['result', 'version', 'id'])
        claims = make([['A', 'passed', 'release']], ['id', 'answer', 'version'])
        result = audit(source, claims, keys=[[2, 0], [1, 2]], value=[0, 1])
        self.assertEqual(result['rows'][0]['code'], 'MATCH')

    def test_same_value_wrong_version_citation_never_passes(self):
        row = check(self.src, self.answer(version='v2'), citation=4)['rows'][0]
        self.assertEqual((row['status'], row['code']), ('INCOMPLETE', 'CITATION_KEY_MISMATCH'))
        self.assertEqual((row['source'], row['original_source'], row['suggestion']), (0, 0, 1))
        self.assertEqual(row['evidence_rows'], [0, 1])
        self.assertIn('version', row['reason'])
        self.assertIn('v2', row['reason'])

    def test_citations_strict_one_based_range_and_r_prefix(self):
        for ref in ('1', 'R1', '2', 'R2'):
            row = check(self.src, self.answer(version='v2' if ref.endswith('2') else 'v1', ref=ref), citation=4)['rows'][0]
            self.assertEqual(row['status'], 'COMPLETE')
        for ref in ('', '0', 'R0', '01', 'R01', '+1', '-1', '1.0', '1e0', ' 1', '1 ', 'r1', 'R 1', '3', '９', '9'*5000):
            with self.subTest(ref=ref[:30]):
                row = check(self.src, self.answer(ref=ref), citation=4)['rows'][0]
                self.assertEqual((row['status'], row['code'], row['source']), ('INCOMPLETE', 'CITATION_INVALID', None))
                self.assertEqual(row['suggestion'], 0)
                self.assertEqual(row['evidence_rows'], [0])

    def test_override_records_original_and_only_changes_evidence_row(self):
        claims = self.answer(version='v2')
        before = claims.info()
        row = check(self.src, claims, citation=4, overrides={'0': 1})['rows'][0]
        self.assertEqual(row['status'], 'COMPLETE')
        self.assertEqual((row['original_citation'], row['original_source'], row['source']), ('1', 0, 1))
        self.assertEqual(row['override'], {'from': 0, 'to': 1})
        self.assertEqual(claims.info(), before)
        wrong = check(self.src, self.answer(), citation=4, overrides={'0': 1})['rows'][0]
        self.assertEqual(wrong['code'], 'CITATION_KEY_MISMATCH')
        bad_value = check(self.src, self.answer(value='11'), overrides={'0': 0})['rows'][0]
        self.assertEqual(bad_value['code'], 'VALUE_MISMATCH')

    def test_override_can_replace_invalid_citation_but_preserves_raw(self):
        row = check(self.src, self.answer(ref='bad'), citation=4, overrides={'0': 0})['rows'][0]
        self.assertEqual(row['status'], 'COMPLETE')
        self.assertEqual((row['original_citation'], row['original_source'], row['override']),
                         ('bad', None, {'from': None, 'to': 0}))

    def test_no_match_and_missing_keys(self):
        self.assertEqual(check(self.src, self.answer(version='v3'))['rows'][0]['code'], 'KEY_NOT_FOUND')
        for marker in ('', 'N/A', 'none', 'unknown', '—', ' null '):
            row = check(self.src, self.answer(version=marker))['rows'][0]
            self.assertEqual((row['code'], row['suggestion']), ('CLAIM_KEY_MISSING', None))
        source = make([['A', 'N/A', '10', 'ms', '']])
        self.assertEqual(check(source, self.answer())['rows'][0]['status'], 'INCOMPLETE')

    def test_keys_remain_exact_strings_false_zero_and_spaces(self):
        for version in ('0', 'false', ' v1', 'V1'):
            self.assertEqual(check(self.src, self.answer(version=version))['rows'][0]['code'], 'KEY_NOT_FOUND')

    def test_complete_duplicates_numeric_equivalence_and_conflicts(self):
        for second, status, code in [('10.00', 'COMPLETE', 'MATCH'), ('11', 'CONFLICT', 'GROUP_CONFLICT')]:
            source = make([['A', 'v1', '10', 'ms', ''], ['A', 'v1', second, 'ms', '']])
            row = check(source, self.answer())['rows'][0]
            self.assertEqual((row['status'], row['code']), (status, code))
            self.assertEqual(row['suggestion'], 0 if status == 'COMPLETE' else None)
        source = make([['A', 'v1', '10', 'ms', ''], ['A', 'v1', '10', 's', '']])
        self.assertEqual(check(source, self.answer())['rows'][0]['code'], 'GROUP_CONFLICT')

    def test_same_key_partial_value_or_unit_blocks_any_reference_order(self):
        for value, unit in [('', 'ms'), ('73', ''), ('10', 'N/A'), ('unknown', 'ms')]:
            for reverse in (False, True):
                rows = [['A', 'v1', '10', 'ms', ''], ['A', 'v1', value, unit, '']]
                if reverse:
                    rows.reverse()
                source = make(rows)
                result = check(source, self.answer(), overrides={'0': int(reverse)})
                row = result['rows'][0]
                self.assertEqual((row['status'], row['code'], row['suggestion']),
                                 ('INCOMPLETE', 'GROUP_MEASUREMENT_MISSING', None))
                self.assertIn(1-int(reverse), row['evidence_rows'])

    def test_different_group_partial_or_conflicting_rows_do_not_pollute(self):
        source = make([['A', 'v1', '10', 'ms', ''], ['B', 'v1', '20', '', ''],
                       ['A', 'v2', '10', 'ms', ''], ['A', 'v2', '11', 'ms', '']])
        self.assertEqual(check(source, self.answer())['rows'][0]['code'], 'MATCH')

    def test_claim_missing_value_unit_and_unsupported_numbers(self):
        self.assertEqual(check(self.src, self.answer(value='N/A'))['rows'][0]['code'], 'CLAIM_VALUE_MISSING')
        self.assertEqual(check(self.src, self.answer(unit=''))['rows'][0]['code'], 'CLAIM_UNIT_MISSING')
        for value in ('1e1', '+Infinity', '.10', '10 ', '1,000'):
            row = check(self.src, self.answer(value=value))['rows'][0]
            self.assertEqual((row['status'], row['code'], row['suggestion']), ('OUTPUT_MISMATCH', 'VALUE_MISMATCH', None))

    def test_wrong_unit_value_and_suggestion_must_support_current_submission(self):
        for options, code in [(dict(unit='s'), 'UNIT_MISMATCH'), (dict(value='9'), 'VALUE_MISMATCH')]:
            row = check(self.src, self.answer(version='v2', **options), citation=4)['rows'][0]
            self.assertEqual(row['code'], 'CITATION_KEY_MISMATCH')
            self.assertIsNone(row['suggestion'])
            row = check(self.src, self.answer(**options))['rows'][0]
            self.assertEqual((row['status'], row['code']), ('OUTPUT_MISMATCH', code))
            self.assertIsNone(row['suggestion'])

    def test_source_unsupported_formats_are_conservative(self):
        for value in ('1e1', 'Infinity', '9'*129):
            for duplicate in (False, True):
                rows = [['A', 'v1', value, 'ms', '']]
                if duplicate:
                    rows.insert(0, ['A', 'v1', '10', 'ms', ''])
                row = check(make(rows), self.answer())['rows'][0]
                self.assertEqual(row['status'], 'CONFLICT' if duplicate else 'INCOMPLETE')
                self.assertEqual(row['code'], 'SOURCE_VALUE_UNSUPPORTED')
                self.assertIsNone(row['suggestion'])

    def test_no_unit_column_still_blocks_same_key_missing_value(self):
        source = make([['A', '72'], ['A', 'N/A']], ['id', 'value'])
        claims = make([['A', '72']], ['id', 'answer'])
        result = audit(source, claims, keys=[[0, 0]], value=[1, 1])
        self.assertEqual(result['rows'][0]['code'], 'GROUP_MEASUREMENT_MISSING')
        self.assertIn(1, result['rows'][0]['evidence_rows'])
        self.assertIsNone(result['rows'][0]['suggestion'])

    def test_override_cannot_hide_group_conflict_or_incomplete_record(self):
        for extra, expected in [(['A', 'v1', '11', 'ms', ''], 'GROUP_CONFLICT'),
                                (['A', 'v1', '73', '', ''], 'GROUP_MEASUREMENT_MISSING')]:
            source = make([['A', 'v1', '10', 'ms', ''], extra])
            row = check(source, self.answer(ref='bad'), citation=4, overrides={'0': 0})['rows'][0]
            self.assertEqual(row['code'], expected)
            self.assertIsNone(row['suggestion'])

    def test_large_source_cell_is_shared_across_many_rejected_claims(self):
        source = make([['A', 'x'*500000]], ['id', 'value'])
        claims = make([['A', 'wrong']]*2000, ['id', 'answer'])
        result = audit(source, claims, keys=[[0, 0]], value=[1, 1])
        self.assertEqual(len(result['evidence']), 1)
        self.assertTrue(all(row['code'] == 'VALUE_MISMATCH' for row in result['rows']))
        self.assertLess(len(json.dumps(result)), 3_000_000)

    def test_exact_signed_long_precision_and_text(self):
        number = '-10.' + '0'*70 + '1'
        source = make([['A', 'v1', number, 'ms', '']])
        self.assertEqual(check(source, self.answer(value=number))['rows'][0]['code'], 'MATCH')
        self.assertEqual(check(source, self.answer(value='-10'))['rows'][0]['code'], 'VALUE_MISMATCH')
        for text in ('passed', '3 stars', '2026-Q4', '10 mg detected'):
            source = make([['A', 'v1', text, 'ms', '']])
            self.assertEqual(check(source, self.answer(value=text))['rows'][0]['code'], 'MATCH')
            self.assertEqual(check(source, self.answer(value=text+' '))['rows'][0]['code'], 'VALUE_MISMATCH')

    def test_invalid_configuration_and_overrides_raise_valueerror(self):
        cases = [dict(keys=[]), dict(keys=[[0]]), dict(keys=[(0, 0)]), dict(keys=[[True, 0]]),
                 dict(keys=[[0, 0], [0, 1]]), dict(keys=[[0, 0], [1, 0]]),
                 dict(value=[0, 2]), dict(value=[2, 1]), dict(value=[-1, 2]),
                 dict(unit=[2, 3]), dict(citation=3), dict(citation=True), dict(citation=99),
                 dict(overrides=[]), dict(overrides={'00': 0}), dict(overrides={0: 0}),
                 dict(overrides={'1': 0}), dict(overrides={'0': True}), dict(overrides={'0': 2}),
                 dict(overrides={'0': -1}), dict(overrides={'0': '1'}), dict(overrides={'9'*5000: 0})]
        for options in cases:
            with self.subTest(options=str(options)[:100]), self.assertRaises(ValueError):
                check(self.src, self.answer(), **options)
        with self.assertRaises(ValueError):
            audit(None, self.answer(), keys=[[0, 0]], value=[2, 2])

    def test_citations_reconstruct_both_snapshots_and_keep_zero_based_rows(self):
        claims = self.answer(version='v2')
        result = check(self.src, claims, citation=4)
        for row in result['rows']:
            for cell in row['claim_citations']:
                self.assertEqual(cell['raw'], claims.info()['rows'][cell['row']][cell['col']])
                self.assertEqual((cell['table_id'], cell['sha']), (claims.id, claims.info()['sha']))
            for index in row['evidence_rows']:
                for cell in result['evidence'][str(index)]:
                    self.assertEqual(cell['row'], index)
                    self.assertEqual(cell['raw'], self.src.info()['rows'][index][cell['col']])
                    self.assertEqual((cell['table_id'], cell['sha']), (self.src.id, self.src.info()['sha']))
        json.dumps(result, ensure_ascii=False, allow_nan=False)

    def test_2000_rows_indexed_and_shared_group_evidence_is_bounded(self):
        source = make([[str(i), 'v1', str(i), 'ms', ''] for i in range(2000)])
        claims = make([[str(i), 'v1', str(i), 'ms', ''] for i in range(2000)])
        start = time.perf_counter()
        result = check(source, claims)
        self.assertEqual(len(result['rows']), 2000)
        self.assertTrue(all(r['status'] == 'COMPLETE' for r in result['rows']))
        self.assertLess(time.perf_counter()-start, 10)
        duplicate = make([['A', 'v1', '10', 'ms', '']]*2000)
        result = check(duplicate, duplicate)
        self.assertEqual(len(result['evidence']), 1)
        self.assertTrue(all(len(row['evidence_rows']) == 1 for row in result['rows']))
        self.assertLess(len(json.dumps(result)), 4_000_000)

    def test_large_headers_not_repeated_in_citations_or_reasons(self):
        huge = '字段'*10000
        source = make([['A', '10']], [huge, 'value'])
        claims = make([['N/A', '10']]*2000, [huge, 'value'])
        result = audit(source, claims, keys=[[0, 0]], value=[1, 1])
        self.assertTrue(all(len(row['reason']) < 600 for row in result['rows']))
        self.assertLess(len(json.dumps(result, ensure_ascii=False)), 2_000_000)
