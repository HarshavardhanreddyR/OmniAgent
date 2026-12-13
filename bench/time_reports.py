"""Warm-process verification overhead with frozen inputs and no network or disk writes in timed code."""
import csv
import gc
import io
import json
import math
import platform
from pathlib import Path
from hashlib import sha256
from statistics import median
from time import perf_counter_ns
from sys import argv

from omniagent import EvidenceVerifier, Table
from .report_baseline import strict_join


def measure(n):
    source = [dict(api='cart', build=str(i), p95=str(80+i), unit='ms') for i in range(n)]
    records = [dict(row, ref='R'+str(i+1)) for i,row in enumerate(source)]
    keys = ['api','build']
    expected = [{k:r[k] for k in keys} for r in source]
    s = io.StringIO(newline='')
    w = csv.DictWriter(s, fieldnames=list(source[0]))
    w.writeheader()
    w.writerows(source)
    verifier = EvidenceVerifier(Table(s.getvalue().encode(),'input.csv'), keys=keys, value='p95',
                                unit='unit', expected=expected)
    src_sha = sha256(s.getvalue().encode()).hexdigest()

    def join_with_cells():
        """Additional control for all-valid fixtures, with two-sided cell receipts."""
        if not strict_join(source,keys,'p95','unit',expected,records):
            return False
        digest = sha256(json.dumps(records, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        receipts = []
        for i, r in enumerate(records):
            j = int(r['ref'][1:])-1
            receipts.append({
                'source': [dict(row=j, col=k, raw=v, sha=src_sha) for k,v in enumerate(source[j].values())],
                'claim': [dict(row=i, col=k, raw=v, sha=digest) for k,v in enumerate(r.values())],
                'status': 'COMPLETE'})
        return len(receipts)==len(records)

    methods = {
        'join_with_cells': join_with_cells,
        'join': lambda: strict_join(source,keys,'p95','unit',expected,records),
        'sdk': lambda: verifier.verify(records)['allowed']
    }
    samples = {k:[] for k in methods}
    for _ in range(3):
        for fn in methods.values():
            if not fn():
                raise RuntimeError('bad warmup')
    for trial in range(30):
        order = list(methods)
        i = trial%len(order)
        for name in order[i:]+order[:i]:
            gc.collect()
            t0 = perf_counter_ns()
            valid = methods[name]()
            elapsed = (perf_counter_ns()-t0)/1e6
            if valid is not True:
                raise RuntimeError('bad result')
            samples[name].append(elapsed)
    return {k:dict(median_ms=median(xs), p95_ms=sorted(xs)[math.ceil(.95*len(xs))-1], values_ms=xs)
            for k,xs in samples.items()}


if __name__ == '__main__':
    result = {'python':platform.python_version(), 'scope':'all valid, prepared sources and rules, SDK includes audit trail',
              'sizes':{n:measure(n) for n in (1,100,2000)}}
    with Path(argv[1]).open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2)
    for n, ms in result['sizes'].items():
        print(n, {k:(round(d['median_ms'],3),round(d['p95_ms'],3)) for k,d in ms.items()})
