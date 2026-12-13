"""M0 analytical counterexamples. No external data or model. Run without -O."""
from fractions import Fraction as F
from itertools import product

# One remaining call. Old G for one missing field = probability / cost.
actions = {'cheap': (F(3,5),1), 'deep': (F(9,10),2)}
old=max(actions,key=lambda a:actions[a][0]/actions[a][1])
best=max(actions,key=lambda a:actions[a][0])
assert (old,best)==('cheap','deep')
print('one_call budget=2 G=',old,actions[old][0],'optimal=',best,actions[best][0])

# Identical marginals for two fields on one page. Probability masses in tenths.
def dist(both):
    return {(1,1):both,(1,0):5-both,(0,1):5-both,(0,0):both}
for n in (0,5):
    d=dist(n)
    p,q=[F(sum(v*k[i] for k,v in d.items()),10) for i in (0,1)]
    assert sum(d.values())==10 and p==q==F(1,2)
    print('same_page product=',p*q,'actual=',F(d[1,1],10))

# Latent scope matches A or B equally. Only matching lookup returns
# a usable receipt. A miss is empty and does not prove the other scope.
# A certificate requires BOTH a scope receipt and the matching field.
worlds=('A','B')
def run(w,seq):
    scope=None
    hits=set()
    for action in seq:
        if action=='map':
            scope=w
        elif action==w:
            hits.add(w)
    return scope in hits
fixed=max(sum(run(w,s) for w in worlds) for s in product(('map','A','B'),repeat=2))
def adaptive(w):
    # map is the only way to obtain the scope ID
    observed={'map':w}['map']
    return run(w,('map',observed))
adapt=sum(adaptive(w) for w in worlds)
assert (fixed,adapt)==(1,2)
print('scope two calls: best fixed',fixed,'/2; map then branch',adapt,'/2')
