"""Full recomputation from a candidate and separately supplied host sources."""
from dataclasses import dataclass
from .contracts import Claim, Decision, Finding, GROUP_KEYS, InputError, REGISTRY, TaskSpec, fail, parse_bundle, parse_task
from .host import make_receipts, verify_receipts
from .validators import normalize


@dataclass(frozen=True)
class Citation:
    eid: str
    receipt_id: str
    artifact_sha256: str
    source_revision: str
    locator: str
    group: tuple
    field: str
    raw: object
    raw_unit: str | None
    normalized_value: object
    unit: str | None
    binding_ids: tuple
    extractor_version: str = 'structured_v1'


def source_group(source, row):
    return source['paper'], source['revision'], row['sample'], row['experiment']


def same(a, b):
    return type(a) is type(b) and a == b


def in_scope(spec, g):
    return None not in g and all(dict(zip(GROUP_KEYS, g))[k] == v for k, v in spec.scope)


def validate(bundle, sources, receipts):
    """Return findings, immutable citations and diagnostics; receipts are HOST input."""
    valid, receipt_errors = verify_receipts(sources, receipts)
    bindings = {b.bid: b for b in bundle.bindings}
    rows = {rid: {r['locator']: r for r in source['records']} for rid, source in sources.items()}
    groups, diagnostics, citations = {}, [], []
    states = {}
    for e in bundle.evidence:
        candidates = [bindings.get(bid) for bid in e.binding_ids]
        hinted = [b.group for b in candidates if b is not None and in_scope(bundle.task, b.group)]
        for g in hinted:
            groups.setdefault(g, {})
        def reject(state, reason):
            diagnostics.append((e.eid, state, reason))
            for g in hinted:
                states.setdefault((g, e.field), []).append((state, reason))
        if e.receipt_id not in valid:
            reject('INVALID', receipt_errors.get(e.receipt_id, 'MISSING_RECEIPT'))
            continue
        row = rows[e.receipt_id].get(e.locator)
        if row is None:
            reject('INVALID', 'MISSING_LOCATOR')
            continue
        source = sources[e.receipt_id]
        g = source_group(source, row)
        if not candidates or any(b is None or b.receipt_id != e.receipt_id or
                b.locator != e.locator or b.group != g for b in candidates):
            reject('INVALID', 'BINDING_MISMATCH_OR_MISSING: binding must point to the actual source row')
            continue
        if not in_scope(bundle.task, g):
            reject('UNKNOWN' if None in g else 'OUT_OF_SCOPE', 'unknown or out-of-scope group cannot join')
            continue
        if row['status'] == 'withdrawn':
            reject('STALE', 'WITHDRAWN at host source')
            continue
        if e.status != row['status'] or e.field != row['field'] or not same(e.raw, row['value']) or e.unit != row['unit']:
            reject('INVALID', 'SOURCE_MISMATCH: raw value, field, unit or status changed')
            continue
        if row['value'] is None:
            reject('UNKNOWN', 'explicit unknown value; not false')
            continue
        try:
            value, unit = normalize(e.field, row['value'], row['unit'])
            proposed, _ = normalize(e.field, e.normalized, unit)
        except InputError as exc:
            reject('INVALID', str(exc))
            continue
        if not same(value, proposed):
            reject('INVALID', 'NORMALIZED_MISMATCH')
            continue
        groups[g].setdefault(e.field, []).append((e.eid, value, unit))
        citations.append(Citation(e.eid, e.receipt_id, valid[e.receipt_id].output_hash,
                                  source['source_revision'], e.locator, g, e.field, row['value'],
                                  row['unit'], value, unit, e.binding_ids))
    findings = []
    for g, fields in sorted(groups.items()):
        for field in bundle.task.required:
            supports = fields.get(field, [])
            # Inspect all currently observed host records, including counterevidence
            # omitted by the candidate. Their scope is the host-recorded scope.
            observed = []
            for rid in valid:
                for row in sources[rid]['records']:
                    if source_group(sources[rid], row) != g or row['field'] != field or row['status'] != 'active' or row['value'] is None:
                        continue
                    try:
                        value, unit = normalize(field, row['value'], row['unit'])
                        observed.append((rid+':'+row['locator'], value, unit))
                    except InputError:
                        continue
            values = {(type(v).__name__, v, u) for _, v, u in observed}
            if len(values) > 1:
                state, reason = 'CONFLICT', 'unresolved values or dimensions in this group'
            elif observed and field in dict(bundle.task.filters) and not same(
                    observed[0][1], normalize(field, dict(bundle.task.filters)[field], observed[0][2])[0]):
                state, reason = 'FAIL', 'filter not satisfied: host observations uniquely disprove it, including uncited records'
            elif not supports:
                prior = states.get((g, field), [])
                state, reason = prior[0] if prior else ('MISSING', 'no cited valid support')
            else:
                value, unit = supports[0][1:]
                filters = dict(bundle.task.filters)
                if field in filters:
                    target, _ = normalize(field, filters[field], unit)
                    state = 'PASS' if same(value, target) else 'FAIL'
                    reason = 'filter satisfied' if state == 'PASS' else 'filter not satisfied'
                else:
                    state, reason = 'PASS', 'source replay verified'
            findings.append(Finding(g, field, state, tuple(s[0] for s in supports),
                                     tuple(x[0] for x in observed) if state == 'CONFLICT' else (),
                                     reason, REGISTRY[field]))
    return tuple(findings), tuple(citations), tuple(diagnostics)


def evaluate(spec, findings, citations, proposed_claims=None, diagnostics=()):
    groups = sorted({f.group for f in findings})
    review = False
    mismatch = False
    for g in groups:
        current = [f for f in findings if f.group == g]
        # A group with a known failed condition cannot be made viable by resolving
        # an unrelated numeric conflict.
        review |= any(f.state == 'CONFLICT' for f in current) and not any(f.state == 'FAIL' for f in current)
        if len(current) != len(spec.required) or any(f.state != 'PASS' for f in current):
            continue
        selected = tuple(c for c in citations if c.group == g and c.field in spec.required)
        claims = []
        for field in spec.required:
            entries = sorted((c for c in selected if c.field == field), key=lambda c: c.eid)
            c = entries[0]
            claims.append(Claim(field, c.normalized_value, c.unit, tuple(x.eid for x in entries), REGISTRY[field]))
        claims = tuple(claims)
        if proposed_claims is not None:
            # Exact template comparison binds both the answer and its actual citations.
            expected = {c.field: c for c in claims}
            submitted = {c.field: c for c in proposed_claims}
            if expected != submitted:
                mismatch = True
                continue
        return Decision('COMPLETE', 'all required fields replayed within one group', g,
                        claims, findings, diagnostics, selected)
    if mismatch:
        return Decision('OUTPUT_MISMATCH', 'candidate value, unit, transform or citations differ from replay',
                        findings=findings, gaps=diagnostics)
    return Decision('REVIEW' if review else 'INCOMPLETE',
                    'relevant unresolved conflict' if review else 'no supported group satisfies all requirements',
                    findings=findings, gaps=diagnostics or (('NO_GROUP', 'MISSING', 'no known in-scope group'),))


def check(data, sources, receipts=None, *, expected_task=None):
    """Candidate data is untrusted. sources/receipts must be supplied by the host.

    Without receipts, create them from the actual host source snapshots. No tool
    invocation, environment modification, or network access occurs.
    """
    bundle = parse_bundle(data)
    if expected_task is not None:
        locked = expected_task if type(expected_task) is TaskSpec else parse_task(expected_task)
        if bundle.task != locked:
            fail('$.task', 'HOST_TASK_MISMATCH: candidate changed the frozen developer task')
    if receipts is None:
        receipts = make_receipts(sources)
    findings, citations, diagnostics = validate(bundle, sources, receipts)
    return evaluate(bundle.task, findings, citations, bundle.proposed_claims, diagnostics)


def check_untrusted(data, sources, *, expected_task, receipts=None):
    """Candidate-facing host API: an independently frozen task is mandatory."""
    if expected_task is None:
        fail('$.host.expected_task', 'host-frozen task is required for untrusted candidates')
    return check(data, sources, receipts=receipts, expected_task=expected_task)
