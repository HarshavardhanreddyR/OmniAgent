"""Trusted host boundary. Callers, not candidate documents, choose source files.

Hashes detect mutation, not authenticity of a paper or manual transcription.
"""
from dataclasses import fields
from hashlib import sha256
import json
from pathlib import Path
from .contracts import (Receipt, fail, field_value, integer, loads, obj, text, unique)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return sha256(value.encode('utf-8')).hexdigest()


def validate_source(source, path):
    obj(source, ('paper', 'revision', 'source_revision', 'records'), path, ('uri',))
    for key in ('paper', 'revision', 'source_revision'):
        text(source[key], path+'.'+key)
    if 'uri' in source:
        text(source['uri'], path+'.uri')
    if type(source['records']) is not list:
        fail(path+'.records', 'expected array')
    seen = set()
    for i, row in enumerate(source['records']):
        p = f'{path}.records[{i}]'
        obj(row, ('locator', 'sample', 'experiment', 'field', 'value', 'unit', 'status'), p)
        loc = text(row['locator'], p+'.locator')
        if loc in seen:
            fail(p+'.locator', 'duplicate locator')
        seen.add(loc)
        for key in ('sample', 'experiment'):
            if row[key] is not None:
                text(row[key], p+'.'+key)
        field_value(row['field'], row['value'], p+'.value')
        if row['unit'] is not None:
            text(row['unit'], p+'.unit')
        if row['status'] not in ('active', 'withdrawn'):
            fail(p+'.status', 'expected active or withdrawn')
    return source


def make_receipts(sources):
    if type(sources) is not dict:
        fail('$.sources', 'host sources must be an ID-to-source object')
    out = []
    for rid, source in sorted(sources.items()):
        text(rid, '$.sources.ID')
        validate_source(source, '$.sources.'+rid)
        snapshot = canonical(source)
        hashed = digest(snapshot)
        out.append(Receipt(rid, 'read_structured', digest(rid), snapshot, hashed,
                           0, 0, 0, 'offline-'+hashed, source['source_revision']))
    return tuple(out)


def verify_receipts(sources, receipts):
    expected = {r.receipt_id: r for r in make_receipts(sources)}
    if type(receipts) not in (tuple, list) or any(type(r) is not Receipt for r in receipts):
        fail('$.host.receipts', 'expected host Receipt sequence')
    unique(receipts, 'receipt_id', '$.host.receipts')
    valid, errors = {}, {}
    for r in receipts:
        # Compare every field to the current host snapshot, not to self-reported hashes.
        wanted = expected.get(r.receipt_id)
        if wanted is None or any(type(getattr(r, f.name)) is not type(getattr(wanted, f.name)) or
                                 getattr(r, f.name) != getattr(wanted, f.name) for f in fields(Receipt)):
            errors[r.receipt_id] = 'INVALID_RECEIPT: does not match current host snapshot'
        else:
            valid[r.receipt_id] = r
    return valid, errors


def read_sources(directory):
    path = Path(directory)
    if not path.is_dir():
        raise OSError(f'host sources directory unavailable: {path}')
    result = {}
    for file in sorted(path.glob('*.json')):
        rid = file.stem
        if rid in result:
            fail('$.sources.'+rid, 'duplicate receipt ID')
        result[rid] = validate_source(loads(file.read_text(encoding='utf-8-sig')), str(file))
    return result
