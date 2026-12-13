"""Strict immutable contracts and JSON parser for the registered research domain."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
import re

GROUP_KEYS = ('paper', 'revision', 'sample', 'experiment')
REGISTRY = {'rate': 'rate_v1', 'light': 'text_v1', 'donor_added': 'explicit_bool_v1'}
MAX_INTEGER_DIGITS = 128
MAX_FRACTION_DIGITS = 128
DECIMAL_PATTERN = re.compile(r'(?:0|[1-9][0-9]{0,127})(?:\.[0-9]{1,128})?\Z')


class InputError(ValueError):
    pass


class _FractionalToken(str):
    """Retain a forbidden JSON token without any numeric conversion."""


def fail(path, reason):
    raise InputError(f'{path}: {reason}')


def obj(value, keys, path, optional=()):
    if type(value) is not dict:
        fail(path, 'expected object')
    for key in value:
        if key not in keys and key not in optional:
            fail(f'{path}.{key}', 'unknown field')
    for key in keys:
        if key not in value:
            fail(f'{path}.{key}', 'required field missing')
    return value


def text(value, path):
    if type(value) is not str or not value.strip():
        fail(path, 'expected nonempty string')
    return value


def integer(value, path):
    if type(value) is not int or value < 0:
        fail(path, 'expected nonnegative integer, excluding bool')
    return value


def strings(value, path, allow_empty=False):
    if type(value) is not list or (not allow_empty and not value):
        fail(path, 'expected nonempty array')
    result = tuple(text(v, f'{path}[{i}]') for i, v in enumerate(value))
    if len(set(result)) != len(result):
        fail(path, 'duplicate value')
    return result


def field_value(field, value, path):
    text(field, path+'.field')
    if field not in REGISTRY:
        fail(path, 'unregistered field')
    if value is None:
        return None
    if field == 'donor_added':
        if type(value) is not bool:
            fail(path, 'expected explicit boolean or null')
    elif field == 'light':
        text(value, path)
    else:
        if type(value) not in (str, int):
            fail(path, 'expected decimal string or integer; float is forbidden to prevent precision loss')
        if type(value) is int:
            if value < 0 or value.bit_length() > 426 or len(str(value)) > MAX_INTEGER_DIGITS:
                fail(path, 'integer out of bounds: at most 128 nonnegative digits')
        elif len(value) > 257 or DECIMAL_PATTERN.fullmatch(value) is None:
            fail(path, 'expected ordinary nonnegative decimal: at most 128 integer and 128 fractional digits; no exponent, sign or whitespace')
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            fail(path, 'invalid decimal')
        if not number.is_finite() or number < 0:
            fail(path, 'expected finite nonnegative decimal')
    return value


def group(value, path):
    obj(value, GROUP_KEYS, path)
    return tuple(None if value[k] is None else text(value[k], f'{path}.{k}') for k in GROUP_KEYS)


def unique(items, attribute, path):
    seen = set()
    for i, item in enumerate(items):
        value = getattr(item, attribute)
        if value in seen:
            fail(f'{path}[{i}].{attribute}', 'duplicate ID')
        seen.add(value)


def loads(text_input):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                fail(f'$..{key}', 'duplicate JSON key')
            out[key] = value
        return out
    try:
        def bounded_integer(token):
            if len(token.lstrip('-')) > MAX_INTEGER_DIGITS:
                fail('$', 'JSON integer token exceeds 128 digits')
            return int(token)
        data = json.loads(text_input, object_pairs_hook=pairs, parse_float=_FractionalToken, parse_int=bounded_integer,
                          parse_constant=lambda value: fail('$', f'invalid JSON number {value}'))
        def reject_decimal_tokens(value, path):
            if isinstance(value, _FractionalToken):
                fail(path, 'JSON fractional/exponent numeric literal forbidden; use an exact decimal string')
            if type(value) is dict:
                for key, item in value.items():
                    reject_decimal_tokens(item, path+'.'+key)
            elif type(value) is list:
                for i, item in enumerate(value):
                    reject_decimal_tokens(item, f'{path}[{i}]')
        reject_decimal_tokens(data, '$')
        return data
    except (json.JSONDecodeError, UnicodeError) as exc:
        fail('$', str(exc))


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    domain: str
    scope: tuple
    group_by: tuple
    required: tuple
    filters: tuple
    validators: tuple
    allowed_tools: tuple
    budget: tuple
    schema: int = 1


@dataclass(frozen=True)
class Binding:
    bid: str
    receipt_id: str
    locator: str
    group: tuple


@dataclass(frozen=True)
class Evidence:
    eid: str
    receipt_id: str
    locator: str
    binding_ids: tuple
    field: str
    raw: object
    normalized: object
    unit: str | None
    status: str


@dataclass(frozen=True)
class Receipt:
    receipt_id: str
    tool: str
    args_hash: str
    input_snapshot: str
    output_hash: str
    exit_status: int
    duration_ms: int
    charged: int
    run_id: str
    source_revision: str


@dataclass(frozen=True)
class Finding:
    group: tuple
    field: str
    state: str
    support_ids: tuple
    counter_ids: tuple
    reason: str
    validator_version: str


@dataclass(frozen=True)
class Claim:
    field: str
    normalized_value: object
    unit: str | None
    eids: tuple
    transform_id: str


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str
    selected_group: tuple | None = None
    claims: tuple = ()
    findings: tuple = ()
    gaps: tuple = ()
    citations: tuple = ()


@dataclass(frozen=True)
class Bundle:
    task: TaskSpec
    bindings: tuple
    evidence: tuple
    proposed_claims: tuple | None = None


def parse_task(data):
    path = '$.task'
    obj(data, ('schema', 'task_id', 'domain', 'scope', 'group_by', 'required',
               'filters', 'validators', 'allowed_tools', 'budget'), path)
    if type(data['schema']) is not int or data['schema'] != 1:
        fail(path+'.schema', 'only schema 1 supported')
    if data['domain'] != 'research':
        fail(path+'.domain', 'unregistered domain')
    scope = obj(data['scope'], ('paper', 'revision', 'sample'), path+'.scope')
    scope = tuple((k, text(v, path+'.scope.'+k)) for k, v in sorted(scope.items()))
    by = strings(data['group_by'], path+'.group_by')
    if by != GROUP_KEYS:
        fail(path+'.group_by', 'must use paper, revision, sample, experiment in order')
    required = strings(data['required'], path+'.required')
    for field in required:
        if field not in REGISTRY:
            fail(path+'.required', 'unregistered field '+field)
    validators = obj(data['validators'], required, path+'.validators')
    for field, version in validators.items():
        if version != REGISTRY[field]:
            fail(path+'.validators.'+field, 'unregistered validator')
    filters = obj(data['filters'], (), path+'.filters', required)
    for field, value in filters.items():
        if field_value(field, value, path+'.filters.'+field) is None:
            fail(path+'.filters.'+field, 'filter cannot be unknown')
    tools = strings(data['allowed_tools'], path+'.allowed_tools')
    if tools != ('read_structured',):
        fail(path+'.allowed_tools', 'only read_structured is registered')
    budget = obj(data['budget'], ('calls', 'cost_units', 'timeout_ms'), path+'.budget')
    budget = tuple((k, integer(v, path+'.budget.'+k)) for k, v in sorted(budget.items()))
    return TaskSpec(text(data['task_id'], path+'.task_id'), 'research', scope, by,
                    required, tuple(sorted(filters.items())), tuple(sorted(validators.items())), tools, budget)


def parse_bundle(data):
    obj(data, ('task', 'bindings', 'evidence'), '$', ('proposed_claims',))
    task = parse_task(data['task'])
    bindings, evidence = [], []
    for key in ('bindings', 'evidence'):
        if type(data[key]) is not list:
            fail('$.'+key, 'expected array')
    for i, b in enumerate(data['bindings']):
        p = f'$.bindings[{i}]'
        obj(b, ('bid', 'receipt_id', 'locator', 'group'), p)
        bindings.append(Binding(text(b['bid'], p+'.bid'), text(b['receipt_id'], p+'.receipt_id'),
                                text(b['locator'], p+'.locator'), group(b['group'], p+'.group')))
    for i, e in enumerate(data['evidence']):
        p = f'$.evidence[{i}]'
        obj(e, ('eid', 'receipt_id', 'locator', 'binding_ids', 'field', 'raw',
                'normalized', 'unit', 'status'), p)
        field = text(e['field'], p+'.field')
        raw = field_value(field, e['raw'], p+'.raw')
        normalized = field_value(field, e['normalized'], p+'.normalized')
        unit = None if e['unit'] is None else text(e['unit'], p+'.unit')
        if field != 'rate' and unit is not None:
            fail(p+'.unit', 'non-numeric field cannot have units')
        if e['status'] not in ('active', 'withdrawn'):
            fail(p+'.status', 'expected active or withdrawn')
        evidence.append(Evidence(text(e['eid'], p+'.eid'), text(e['receipt_id'], p+'.receipt_id'),
                                 text(e['locator'], p+'.locator'), strings(e['binding_ids'], p+'.binding_ids'),
                                 field, raw, normalized, unit, e['status']))
    unique(bindings, 'bid', '$.bindings')
    unique(evidence, 'eid', '$.evidence')
    proposed = None
    if 'proposed_claims' in data:
        proposed = []
        if type(data['proposed_claims']) is not list:
            fail('$.proposed_claims', 'expected array')
        for i, c in enumerate(data['proposed_claims']):
            p = f'$.proposed_claims[{i}]'
            obj(c, ('field', 'normalized_value', 'unit', 'eids', 'transform_id'), p)
            field = text(c['field'], p+'.field')
            value = field_value(field, c['normalized_value'], p+'.normalized_value')
            unit = None if c['unit'] is None else text(c['unit'], p+'.unit')
            proposed.append(Claim(field, value, unit, strings(c['eids'], p+'.eids'),
                                  text(c['transform_id'], p+'.transform_id')))
        unique(proposed, 'field', '$.proposed_claims')
        proposed = tuple(proposed)
    return Bundle(task, tuple(bindings), tuple(evidence), proposed)
