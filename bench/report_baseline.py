"""Independent fixture baseline. Canonical signed decimals, full keys and exact units."""
from decimal import Decimal
import re


def strict_join(source, keys, value, unit, expected, records):
    """Consume already prepared string cells. Only for the documented benchmark domain."""
    required = set(keys) | {value, unit, 'ref'}
    missing = {'', 'unknown', 'n/a', 'null'}
    def absent(x):
        return x.strip().casefold() in missing

    def number(x):
        if not re.fullmatch(r'[+-]?[0-9]{1,128}(?:\.[0-9]{1,128})?', x):
            raise ValueError('not a fixture decimal')
        return Decimal(x)

    def key(r):
        return tuple(r[k] for k in keys)

    groups = {}
    for r in source:
        groups.setdefault(key(r), []).append(r)
    pending = {key(r) for r in expected}
    if len(pending) != len(expected) or len(records) != len(expected) or not pending:
        return False
    for r in records:
        if set(r) != required or any(absent(x) for x in r.values()):
            return False
        k = key(r)
        if k not in pending or k not in groups or not re.fullmatch('R?[1-9][0-9]*', r['ref']):
            return False
        pending.remove(k)
        i = int(r['ref'].removeprefix('R')) - 1
        if not 0 <= i < len(source) or key(source[i]) != k:
            return False
        try:
            if any(absent(s[unit]) or absent(s[value]) or s[unit] != r[unit]
                   or number(s[value]) != number(r[value]) for s in groups[k]):
                return False
        except ValueError:
            return False
    return not pending
