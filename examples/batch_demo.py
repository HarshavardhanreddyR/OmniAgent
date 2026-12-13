"""Run from the repository root: python -B -m examples.batch_demo."""
import json

from studio.batch import audit
from studio.tables import Table


def main():
    source = Table(
        b'product,version,latency,unit\nA,v1,72,ms\nA,v2,72,ms\n', 'source.csv')
    claims = Table(
        b'product,version,answer,unit,reference\nA,v2,72,ms,R1\nA,v1,73,ms,1\n',
        'answers.csv')
    options = dict(keys=[[0, 0], [1, 1]], value=[2, 2], unit=[3, 3], citation=4)
    before = audit(source, claims, **options)
    # Correct evidence row only. The second answer's incorrect 73 stays rejected.
    after = audit(source, claims, **options, overrides={'0': 1})
    auto = audit(source, claims, keys=options['keys'], value=[2, 2], unit=[3, 3])
    assert [r['code'] for r in before['rows']] == ['CITATION_KEY_MISMATCH', 'VALUE_MISMATCH']
    assert [r['code'] for r in after['rows']] == ['MATCH', 'VALUE_MISMATCH']
    assert auto['rows'][0]['source'] == 1
    print(json.dumps(dict(before=before, after=after, automatic=auto),
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
