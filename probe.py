"""Offline diagnostic. Each row is (scope, field, value). All values synthetic."""
from collections import defaultdict
from itertools import product
from collections import Counter

FIELDS = ('rate','light','donor')
def inspect(rows):
    by = defaultdict(lambda: defaultdict(set))
    for key, field, value in rows:
        if field in FIELDS and value is not None:
            by[key][field].add(value)
    gaps = {}
    for key, values in by.items():
        if any(len(v)>1 for v in values.values()):
            continue
        gaps[key] = tuple(f for f in FIELDS if not values[f])
    return gaps

def run(rows, actions, mode, budget=1):
    if mode not in ('flat','terminal','repair') or budget < 0:
        raise ValueError()
    rows, actions, trace = list(rows), list(actions), []
    while True:
        gaps = inspect(rows)
        if mode == 'flat':
            if set(FIELDS) <= {f for _,f,v in rows if v is not None}:
                return 'COMPLETE','mixed-allowed',trace
        else:
            for key in sorted(gaps):
                if not gaps[key]:
                    return 'COMPLETE',key,trace
        if not actions or len(trace)>=budget:
            return 'INCOMPLETE',None,trace
        i = 0
        if mode=='repair':
            def rank(i):
                k,f,_ = actions[i]
                return (len(gaps[k]) if k in gaps and f in gaps[k] else 999,i)
            i=min(range(len(actions)), key=rank)
        key, field, payload=actions.pop(i)
        trace.append((key,field))
        rows.extend(payload)

def cases():
    for a,b,c in product('AB', repeat=3):
        yield [(a,'rate',8),(b,'light','L'),(c,'donor',False)]

if __name__=='__main__':
    for mode in ('flat','terminal','repair'):
        print(mode,dict(Counter(run(x,[],mode)[0] for x in cases())))
        print('one call:',run(list(cases())[1],
            [('B','rate',[('B','rate',9)]),('A','donor',[('A','donor',True)])],mode))
