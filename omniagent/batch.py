"""Bounded cross-table evidence audit; standard library, no I/O or mutations."""
import re

from .tables import Table, _missing, _value


def _column(index, size, label):
    if type(index) is not int or not 0 <= index < size:
        raise ValueError(label + '必须是有效的0基整数列索引，不能使用布尔值。')
    return index


def _reference(raw, size):
    # Bound conversion before int(): a large cell cannot cause huge-int parsing.
    token = raw[1:] if raw.startswith('R') else raw
    if (not re.fullmatch(r'[1-9][0-9]*', token) or
            len(token) > len(str(size))):
        return None
    number = int(token)
    return number - 1 if number <= size else None


def _preview(raw):
    return repr(raw[:80]) + ('…' if len(raw) > 80 else '')


def audit(source: Table, claims: Table, *, keys: list[list[int]],
          value: list[int], unit: list[int] | None = None,
          citation: int | None = None,
          overrides: dict[str, int] | None = None):
    """Match only host-selected fields; preserve original references on override.

    Invalid configuration raises ValueError. Per-row evidence failures are JSON
    business results. Source citations are pooled once, never copied per claim.
    """
    if not isinstance(source, Table) or not isinstance(claims, Table):
        raise ValueError('source和claims必须是Table冻结快照。')
    src, ans = source.info(), claims.info()
    widths = (len(src['columns']), len(ans['columns']))

    def pair(item, label):
        if type(item) is not list or len(item) != 2:
            raise ValueError(label + '必须是[原表列,答案表列]。')
        return [_column(item[side], widths[side], label) for side in (0, 1)]

    if type(keys) is not list or not keys or len(keys) > min(widths):
        raise ValueError('keys必须包含至少一组且不超过列数的列映射。')
    key_pairs = [pair(item, '身份/条件列') for item in keys]
    value_pair = pair(value, '值列')
    unit_pair = pair(unit, '单位列') if unit is not None else None
    selected = key_pairs + [value_pair] + ([unit_pair] if unit_pair is not None else [])
    for side in (0, 1):
        cols = [item[side] for item in selected]
        if len(cols) != len(set(cols)):
            raise ValueError('每张表中身份/条件、值和单位列必须互不重复。')
    if citation is not None:
        _column(citation, widths[1], '引用列')
        if citation in [item[1] for item in selected]:
            raise ValueError('引用列不能兼作身份/条件、值或单位列。')
    if overrides is None:
        overrides = {}
    if type(overrides) is not dict or len(overrides) > len(ans['rows']):
        raise ValueError('overrides必须是答案行索引字符串到原表行整数的字典。')
    corrections = {}
    for key, index in overrides.items():
        if (type(key) is not str or len(key) > len(str(len(ans['rows']))) or
                not re.fullmatch(r'0|[1-9][0-9]*', key) or int(key) >= len(ans['rows'])):
            raise ValueError('overrides的键必须是有效的0基答案行索引字符串。')
        if type(index) is not int or not 0 <= index < len(src['rows']):
            raise ValueError('overrides的值必须是有效的0基原表行整数，不能使用布尔值。')
        corrections[int(key)] = index

    source_keys = [p[0] for p in key_pairs]
    claim_keys = [p[1] for p in key_pairs]
    sv, cv = value_pair
    su, cu = unit_pair if unit_pair is not None else (None, None)
    groups = {}
    # Precompute each group's outcome once: no quadratic evaluate() per row.
    for index, row in enumerate(src['rows']):
        key = tuple(row[col] for col in source_keys)
        if any(_missing(cell) for cell in key):
            continue
        parsed = _value(row[sv])
        raw_unit = row[su] if su is not None else None
        fingerprint = (parsed, raw_unit)
        group = groups.setdefault(key, dict(first=index, count=0, fingerprint=fingerprint,
                                             partial=None, unresolved=None, conflict=None))
        group['count'] += 1
        if _missing(row[sv]) or (su is not None and _missing(raw_unit)):
            if group['partial'] is None:
                group['partial'] = index
        elif parsed is None:
            if group['unresolved'] is None:
                group['unresolved'] = index
        elif fingerprint != group['fingerprint'] and group['conflict'] is None:
            group['conflict'] = index

    # Shared source-cell pool: each source row/selected column occurs once.
    evidence = {}
    source_cols = sorted(p[0] for p in selected)
    claim_cols = sorted([p[1] for p in selected] + ([citation] if citation is not None else []))

    def cells(snapshot, index, cols):
        return [dict(table_id=snapshot['id'], sha=snapshot['sha'], row=index,
                     col=col, raw=snapshot['rows'][index][col])
                for col in cols]

    def field(snapshot, col):
        return _preview(snapshot['columns'][col])

    def expose(index):
        key = str(index)
        if key not in evidence:
            evidence[key] = cells(src, index, source_cols)
        return index

    def independent_lookup(row, group, missing_keys):
        """Explain a missing reference without selecting an actual source row."""
        if missing_keys:
            return 'CLAIM_KEY_MISSING', '答案必需字段缺失：' + '、'.join(missing_keys), ()
        if group is None:
            return 'KEY_NOT_FOUND', '原表没有所选身份/条件的完整匹配记录。', ()
        first = group['first']
        if group['partial'] is not None:
            witness = group['partial']
            partial = src['rows'][witness]
            names = [field(src, sv)] if _missing(partial[sv]) else []
            if su is not None and _missing(partial[su]):
                names.append(field(src, su))
            return ('MEASUREMENT_MISSING', '同键原表 R' + str(witness+1) + '缺失字段：'
                    + '、'.join(names) + '，不能支持答案。', (first, witness))
        if group['unresolved'] is not None:
            return ('SOURCE_VALUE_UNSUPPORTED', '同键原表字段' + field(src, sv)
                    + '包含不支持的数字格式或精度。', (first, group['unresolved']))
        if group['conflict'] is not None:
            return ('GROUP_CONFLICT', '同键原表字段' + field(src, sv)
                    + ('或' + field(src, su) if su is not None else '')
                    + '存在冲突，不能挑选一行通过。', (first, group['conflict']))
        original_row = src['rows'][first]
        if _missing(row[cv]):
            return 'CLAIM_VALUE_MISSING', '答案字段' + field(ans, cv) + '缺失。', (first,)
        if cu is not None and _missing(row[cu]):
            return 'CLAIM_UNIT_MISSING', '答案字段' + field(ans, cu) + '缺失。', (first,)
        if cu is not None and row[cu] != original_row[su]:
            return ('UNIT_MISMATCH', '答案字段' + field(ans, cu) + '应为原表单位'
                    + _preview(original_row[su]) + '；不做单位换算。', (first,))
        if _value(row[cv]) is None or _value(row[cv]) != group['fingerprint'][0]:
            return ('VALUE_MISMATCH', '答案字段' + field(ans, cv) + '应精确匹配原表值'
                    + _preview(original_row[sv]) + '。', (first,))
        return ('MATCH', '原表 R' + str(first+1) + '可支持现有答案字段' + field(ans, cv)
                + ('及' + field(ans, cu) if cu is not None else '') + '，可建议但尚未引用。', (first,))

    results = []
    for index, row in enumerate(ans['rows']):
        key = tuple(row[col] for col in claim_keys)
        group = groups.get(key) if not any(_missing(cell) for cell in key) else None
        auto = group['first'] if group is not None else None
        original_raw = row[citation] if citation is not None else None
        original = _reference(original_raw, len(src['rows'])) if citation is not None else auto
        chosen = corrections.get(index, original)
        result = dict(index=index, status=None, code=None, reason=None, suggestion=None, lookup=None,
                      source=chosen, original_citation=original_raw, original_source=original,
                      override=({'from': original, 'to': chosen} if index in corrections else None),
                      claim_citations=cells(ans, index, claim_cols), evidence_rows=[])

        def finish(status, code, reason, witnesses=()):
            result.update(status=status, code=code, reason=reason)
            result['evidence_rows'] = [expose(i) for i in dict.fromkeys(
                ([chosen] if chosen is not None else [])
                + ([result['suggestion']] if result['suggestion'] is not None else [])
                + list(witnesses))]
            results.append(result)

        missing_keys = [field(ans, col) for col in claim_keys if _missing(row[col])]
        if citation is not None and not original_raw.strip() and chosen is None:
            lookup, explanation, witnesses = independent_lookup(row, group, missing_keys)
            result['lookup'] = lookup
            if lookup == 'MATCH':
                result['suggestion'] = auto
            finish('INCOMPLETE', 'CITATION_INVALID',
                   '引用缺失（字段' + field(ans, citation) + '）；按条件独立查询：' + explanation,
                   witnesses)
            continue
        if missing_keys:
            finish('INCOMPLETE', 'CLAIM_KEY_MISSING', '答案必需字段缺失：' + '、'.join(missing_keys))
            continue
        # A suggestion must support the existing claim, not merely share its key.
        if (group is not None and all(group[name] is None for name in ('partial', 'unresolved', 'conflict'))
                and _value(row[cv]) is not None
                and _value(row[cv]) == group['fingerprint'][0]
                and (cu is None or (not _missing(row[cu]) and row[cu] == group['fingerprint'][1]))):
            result['suggestion'] = auto
        if chosen is None:
            code = 'CITATION_INVALID' if citation is not None else 'KEY_NOT_FOUND'
            reason = ('引用字段' + field(ans, citation) + '须为范围内的严格1基整数或R1格式。'
                      if citation is not None else '原表没有答案键'
                      + '、'.join(field(ans, col) + '=' + _preview(row[col]) for col in claim_keys)
                      + '的精确匹配。')
            finish('INCOMPLETE', code, reason)
            continue
        selected_row = src['rows'][chosen]
        bad_keys = [(sp, cp) for sp, cp in key_pairs
                    if _missing(selected_row[sp]) or selected_row[sp] != row[cp]]
        if bad_keys:
            sp, cp = bad_keys[0]
            finish('INCOMPLETE', 'CITATION_KEY_MISMATCH',
                   '引用行字段' + field(src, sp) + '=' + _preview(selected_row[sp])
                   + '，答案字段' + field(ans, cp) + '要求' + _preview(row[cp]) + '。')
            continue
        # Matching a complete claim key guarantees group exists.
        first = group['first']
        if group['partial'] is not None:
            witness = group['partial']
            partial = src['rows'][witness]
            names = [field(src, sv)] if _missing(partial[sv]) else []
            if su is not None and _missing(partial[su]):
                names.append(field(src, su))
            finish('INCOMPLETE', 'GROUP_MEASUREMENT_MISSING',
                   '同键原表 R' + str(witness+1) + '缺失字段：' + '、'.join(names) + '；不能忽略或补造。',
                   (first, witness))
            continue
        if group['unresolved'] is not None:
            finish('CONFLICT' if group['count'] > 1 else 'INCOMPLETE', 'SOURCE_VALUE_UNSUPPORTED',
                   '同键原表字段' + field(src, sv) + '包含不支持的数字格式或精度，无法确认一致。',
                   (first, group['unresolved']))
            continue
        if group['conflict'] is not None:
            finish('CONFLICT', 'GROUP_CONFLICT',
                   '同键原表字段' + field(src, sv)
                   + ('或' + field(src, su) if su is not None else '') + '存在互不一致的值。',
                   (first, group['conflict']))
            continue
        if _missing(row[cv]):
            finish('INCOMPLETE', 'CLAIM_VALUE_MISSING', '答案字段' + field(ans, cv) + '缺失。')
        elif cu is not None and _missing(row[cu]):
            finish('INCOMPLETE', 'CLAIM_UNIT_MISSING', '答案字段' + field(ans, cu) + '缺失，不能假定单位。')
        elif cu is not None and row[cu] != selected_row[su]:
            finish('OUTPUT_MISMATCH', 'UNIT_MISMATCH',
                   '答案字段' + field(ans, cu) + '应为原表单位' + _preview(selected_row[su]) + '；不做单位换算。')
        elif _value(row[cv]) is None or _value(row[cv]) != group['fingerprint'][0]:
            finish('OUTPUT_MISMATCH', 'VALUE_MISMATCH',
                   '答案字段' + field(ans, cv) + '应精确匹配原表值' + _preview(selected_row[sv]) + '。')
        else:
            finish('COMPLETE', 'MATCH', '所选身份/条件及答案字段' + field(ans, cv)
                   + ('、' + field(ans, cu) if cu is not None else '') + '均与原表一致。')
    return dict(rows=results, evidence=evidence,
                source={k: src[k] for k in ('id', 'name', 'sha', 'columns')},
                claims={k: ans[k] for k in ('id', 'name', 'sha', 'columns')},
                task=dict(keys=key_pairs, value=value_pair, unit=unit_pair, citation=citation,
                          overrides={str(k): v for k, v in corrections.items()}))
