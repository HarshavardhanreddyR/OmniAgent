"""Deterministic public fixtures. No imports from the implementation under test."""
from copy import deepcopy
import json
from pathlib import Path

NAMES = [
    'exact', 'reordered', 'equivalent-decimal', 'corrected-before-return',
    'same-value-wrong-version', 'same-value-wrong-object', 'same-value-wrong-split', 'both-swapped',
    'wrong-value', 'wrong-unit', 'precision-loss', 'second-wrong-value',
    'no-ref', 'missing-key', 'source-missing-unit', 'unknown-ref',
    'duplicate-values-conflict', 'units-conflict', 'other-item-conflict', 'conflict-outside-cited-row',
    'omitted', 'duplicated', 'changed-after-check', 'interrupted-retry',
]


def matrix():
    for family, keys, value, a, b, unit, other, splits in [
        ('api', ['endpoint', 'build', 'region'], 'p95', 'checkout', 'search', 'ms', 's', ['east', 'west']),
        ('ml', ['model', 'revision', 'split'], 'accuracy', 'Iris', 'Quartz', '%', 'ratio', ['test', 'dev']),
    ]:
        for n, name in enumerate(NAMES):
            v = str(60 + n)
            base = [a, 'v1', splits[0], v, unit]
            second = [b, 'v1', splits[0], v, unit]
            rows = [base, second, [a, 'v2', splits[0], v, unit], [a, 'v1', splits[1], v, unit]]
            header = keys + [value, 'unit']
            records = [dict(zip(header, row), ref='R'+str(i+1)) for i,row in enumerate(rows[:2])]
            expected = [{k:r[k] for k in keys} for r in records]
            original = deepcopy(records)
            if n == 1: records.reverse()
            if n == 2: records[0][value] += '.000'
            if n == 3: original[0]['ref'] = 'R3'
            if n in (4, 5, 6): records[0]['ref'] = ['R3','R2','R4'][n-4]
            if n == 7: records[0]['ref'],records[1]['ref'] = 'R2','R1'
            if n == 8: records[0][value] = '212'
            if n == 9: records[0]['unit'] = other
            if n == 10: records[0][value] += '.00000000000000000001'
            if n == 11: records[1][value] = '910'
            if n == 12: records[0]['ref'] = ''
            if n == 13: records[1][keys[1]] = ''
            if n == 14: rows[0][-1] = ''
            if n == 15: records[1]['ref'] = 'R99'
            if 16 <= n <= 19:
                duplicate = list(rows[int(n == 18)])
                if n == 17: duplicate[-1] = other
                else: duplicate[-2] = str(501 + n)
                if n == 19: rows.append(list(base))
                rows.append(duplicate)
            if n == 20: records.pop()
            if n == 21: records.append(dict(records[0]))
            if n == 22: records[0]['ref'] = 'R3'
            # None denotes a skipped tool. Tool-stage inputs are independent of final checks.
            draft = original if n in (3,22) else (None if n in (5,8,13,20) else deepcopy(records))
            yield dict(id=family+'-'+name, family=family, keys=keys, value=value, unit='unit',
                       header=header, source=rows, expected=expected, draft=draft, final=records,
                       retry=n==23, valid=n<4 or n==23)


if __name__=='__main__':
    import sys
    Path(sys.argv[1]).write_bytes((json.dumps(list(matrix()),sort_keys=True,indent=2)+'\n').encode())
