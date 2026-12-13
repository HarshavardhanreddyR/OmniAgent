"""Whole-report boundary: the host freezes scope; candidates supply evidence."""
import csv
from hashlib import sha256
from io import StringIO
import json

from .batch import audit
from .tables import Table, MAX_BYTES, MAX_ROWS, MAX_COLUMNS, _missing


def _csv_bytes(columns, rows):
    """Serialize selected fields, enforcing Table's byte limit before parsing."""
    stream = StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\r\n')
    writer.writerow(columns)
    if stream.tell() > MAX_BYTES:
        raise ValueError('报告表头超出1MiB限制。')
    for row in rows:
        writer.writerow([row[col] for col in columns])
        if stream.tell() > MAX_BYTES:
            raise ValueError('报告超出1MiB限制。')
    raw = stream.getvalue().encode('utf-8')
    if len(raw) > MAX_BYTES:
        raise ValueError('报告超出1MiB限制。')
    return raw


class EvidenceVerifier:
    """Trusted host configuration and side-effect-free whole-report checking.

    Configuration errors raise ValueError. Candidate errors return rejections.
    Successful output preserves the candidate's row order and exact strings.
    """
    def __init__(self, source: Table, *, keys: list[str], value: str,
                 unit: str | None, expected: list[dict[str, str]], citation: str = 'ref'):
        if not isinstance(source, Table):
            raise ValueError('source必须是Table冻结快照。')
        if type(keys) is not list or not keys or len(keys) > MAX_COLUMNS:
            raise ValueError('keys必须是至少一个字段名组成的列表。')
        names = list(keys) + [value] + ([unit] if unit is not None else []) + [citation]
        if any(type(name) is not str or not name.strip() or '\x00' in name for name in names):
            raise ValueError('键、值、单位和引用字段名必须为非空且无NUL的字符串。')
        if len(names) > MAX_COLUMNS or len({name.strip().casefold() for name in names}) != len(names):
            raise ValueError('所选字段及引用字段须互不重复（忽略空格和大小写），总数不超过32。')
        # New snapshot isolates reassignment of the caller's Table internals;
        # original bytes and source_sha are preserved.
        frozen_source = Table(source._raw, source._name)
        info = frozen_source.info()
        for name in names[:-1]:
            if name not in info['columns']:
                raise ValueError('原表缺少所选字段：' + name[:80])
        if type(expected) is not list or not 1 <= len(expected) <= MAX_ROWS:
            raise ValueError('expected必须是1至2000个完整且唯一的预期身份/条件项。')
        keyset = set(keys)
        frozen_expected = set()
        expected_bytes = 0
        for row in expected:
            if type(row) is not dict or len(row) != len(keys) or set(row) != keyset:
                raise ValueError('expected每项必须且只能包含所有keys。')
            if any(type(row[key]) is not str or _missing(row[key]) or '\x00' in row[key] for key in keys):
                raise ValueError('expected所有键值必须为非缺失字符串。')
            identity = tuple(row[key] for key in keys)
            if identity in frozen_expected:
                raise ValueError('expected身份/条件项不能重复。')
            try:
                for cell in identity:
                    if len(cell) > MAX_BYTES:
                        raise ValueError('expected内容总计不能超过1MiB。')
                    expected_bytes += len(cell.encode('utf-8'))
                if expected_bytes > MAX_BYTES:
                    raise ValueError('expected内容总计不能超过1MiB。')
            except UnicodeError as exc:
                raise ValueError('expected必须是有效UTF-8文本。') from exc
            frozen_expected.add(identity)
        try:
            _csv_bytes(names, [])
        except (ValueError, UnicodeError) as exc:
            raise ValueError('宿主报告字段名无法在1MiB UTF-8表格内表示。') from exc
        self._source = frozen_source
        self._source_sha = info['sha']
        self._keys = tuple(keys)
        self._columns = tuple(names)
        self._expected = frozenset(frozen_expected)
        self._fields = frozenset(names)
        self._mapping = dict(keys=[[info['columns'].index(key), i] for i, key in enumerate(keys)],
                             value=[info['columns'].index(value), len(keys)],
                             unit=([info['columns'].index(unit), len(keys)+1] if unit is not None else None),
                             citation=len(names)-1)

    def verify(self, records):
        def refusal(code, reason, index=None, audited=None):
            return dict(allowed=False, code=code, reason=reason, index=index,
                        report_sha=None, source_sha=self._source_sha, output=None, audit=audited)

        if type(records) is not list:
            return refusal('INVALID_RECORDS', '报告必须是字典列表。')
        if len(records) > MAX_ROWS:
            return refusal('TOO_MANY_RECORDS', '报告最多2000个数据项。')
        snapshot = []
        byte_count = 0
        for index, row in enumerate(records):
            if type(row) is not dict:
                return refusal('INVALID_RECORD', '每个报告项必须是字典。', index)
            if any(type(key) is not str for key in row):
                return refusal('INVALID_FIELDS', '报告字段名必须全为字符串。', index)
            if set(row) - self._fields:
                return refusal('UNKNOWN_FIELD', '报告包含宿主未授权的字段。', index)
            if self._fields - set(row):
                return refusal('MISSING_FIELD', '报告项缺少宿主要求的字段，引用字段也不可省略。', index)
            if any(type(cell) is not str for cell in row.values()):
                return refusal('INVALID_VALUE_TYPE', '所有报告字段值必须是字符串。', index)
            copied = row.copy()
            for cell in copied.values():
                if len(cell) > MAX_BYTES:
                    return refusal('RECORDS_TOO_LARGE', '报告内容超出1MiB限制。', index)
                try:
                    byte_count += len(cell.encode('utf-8'))
                except UnicodeError:
                    return refusal('INVALID_ENCODING', '报告包含无法编码为UTF-8的文本。', index)
                if byte_count > MAX_BYTES:
                    return refusal('RECORDS_TOO_LARGE', '报告内容超出1MiB限制。', index)
            snapshot.append(copied)
        seen = set()
        for index, row in enumerate(snapshot):
            identity = tuple(row[key] for key in self._keys)
            if any(_missing(cell) for cell in identity):
                return refusal('CLAIM_KEY_MISSING', '报告必需身份/条件字段缺失或未知。', index)
            if identity not in self._expected:
                return refusal('OUT_OF_SCOPE', '报告身份/条件超出宿主冻结的预期项范围。', index)
            if identity in seen:
                return refusal('DUPLICATE_ITEM', '同一预期身份/条件项被重复提交。', index)
            seen.add(identity)
        if seen != self._expected:
            return refusal('MISSING_ITEM', '报告未一一覆盖全部宿主预期项。')
        try:
            raw = _csv_bytes(self._columns, snapshot)
        except UnicodeError:
            return refusal('INVALID_ENCODING', '报告包含无法编码为UTF-8的文本。')
        except ValueError:
            return refusal('RECORDS_TOO_LARGE', '报告CSV编码后超出1MiB限制。')
        try:
            claims = Table(raw, 'report.csv')
        except ValueError:
            return refusal('INVALID_TABLE_CONTENT', '报告内容无法表示为合法Table（例如包含NUL）。')
        checked = audit(self._source, claims, **self._mapping)
        for row in checked['rows']:
            if row['status'] != 'COMPLETE':
                return refusal(row['code'], row['reason'], row['index'], checked)
        canonical = json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                               separators=(',', ':'), allow_nan=False).encode('utf-8')
        return dict(allowed=True, code='MATCH', reason='全部预期项恰好覆盖且证据核验通过。', index=None,
                    report_sha=sha256(canonical).hexdigest(), source_sha=self._source_sha,
                    output=[row.copy() for row in snapshot], audit=checked)
