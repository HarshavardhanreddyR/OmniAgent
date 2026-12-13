"""Bounded, local CSV/TSV snapshots and one-key evidence verification.

Standard library only. The host owns the Table and chooses the target/schema.
No units, domain facts or experiment assignments are inferred.
"""
import csv
from fractions import Fraction
from hashlib import sha256
from io import StringIO
import re
from threading import RLock
from uuid import uuid4

MAX_BYTES=1024*1024
MAX_ROWS=2000
MAX_COLUMNS=32
_CSV_LOCK=RLock()
_MISSING=frozenset(('', 'n/a', 'na', 'nan', 'null', 'none', 'unknown', 'not available', 'not applicable', '?', '-', '--', '—', '未知', '缺失', '未提供'))
_DECIMAL=re.compile(r'[+-]?[0-9]+(?:\.[0-9]+)?\Z')


def _missing(value):
    return value.strip().casefold() in _MISSING


def _read(text,delimiter):
    # csv's limit is process-local. Restore it even for malformed input; lock
    # concurrent calls in this adapter. No packages/settings are installed.
    with _CSV_LOCK:
        previous=csv.field_size_limit()
        try:
            csv.field_size_limit(MAX_BYTES)
            rows=[]
            for row in csv.reader(StringIO(text,newline=''),delimiter=delimiter,strict=True):
                if len(row)>MAX_COLUMNS:raise ValueError('表格最多允许32列。')
                if len(rows)>=MAX_ROWS+1:raise ValueError('表格最多允许2000行数据，不含表头。')
                rows.append(row)
        except csv.Error as exc:
            raise ValueError('CSV/TSV格式错误：'+str(exc)) from exc
        finally:
            csv.field_size_limit(previous)
    if len(rows)<2:raise ValueError('表格必须包含表头和至少一行数据。')
    header=rows[0]
    if not header or any(not cell.strip() for cell in header):raise ValueError('表头不能为空。')
    names=[cell.strip().casefold() for cell in header]
    if len(names)!=len(set(names)):raise ValueError('表头重复（忽略首尾空格和大小写）。')
    for index,row in enumerate(rows[1:]):
        if len(row)!=len(header):raise ValueError(f'数据行{index}列数不符：应为{len(header)}列，实际{len(row)}列。')
    return tuple(header),tuple(tuple(row) for row in rows[1:])


def _parse(raw,name):
    if type(raw) is not bytes:raise ValueError('表格内容必须是bytes字节串。')
    if not raw or len(raw)>MAX_BYTES:raise ValueError('请选择非空、最多1MiB的UTF-8 CSV/TSV。')
    try:text=raw.decode('utf-8-sig')
    except UnicodeError as exc:raise ValueError('文件不是有效UTF-8，请以UTF-8重新保存。') from exc
    if '\x00' in text:raise ValueError('表格不能包含NUL字符。')
    if name.casefold().endswith('.tsv'):return _read(text,'\t')
    if name.casefold().endswith('.csv'):return _read(text,',')
    alternatives=[]
    for delimiter in (',','\t'):
        try:alternatives.append(_read(text,delimiter))
        except ValueError:pass
    multi=[item for item in alternatives if len(item[0])>1]
    if len(multi)==1:return multi[0]
    if not multi and alternatives and all(item==alternatives[0] for item in alternatives):return alternatives[0]
    raise ValueError('无法唯一确定逗号或制表符分隔格式，请使用正确的.csv或.tsv文件名。')


def _value(raw):
    if _missing(raw):return None
    if _DECIMAL.fullmatch(raw):
        unsigned=raw.lstrip('+-');whole,_,fraction=unsigned.partition('.')
        if len(whole)>128 or len(fraction)>128:return None
        return ('number',Fraction(raw))
    # Unsupported numeric-looking formats must not quietly become a text answer
    # or be split into smaller decimal tokens.
    stripped=re.sub(r'\s+','',raw)
    if (stripped.lstrip('+-−').casefold() in ('nan','inf','infinity') or
        re.fullmatch(r'[+\-−]?(?:[0-9][0-9.,]*|\.[0-9]+)(?:[eE][+\-−]?[0-9]+|[xX×*·]10\^?[+\-−]?[0-9]+)?',stripped) or
        re.fullmatch(r'\([0-9.,]+\)',stripped)):
        return None
    return ('text',raw)


def _index(value,size,label):
    if type(value) is not int or not 0<=value<size:raise ValueError(label+'必须是范围内的0基整数，不能用布尔值。')
    return value


class Table:
    def __init__(self,raw:bytes,name:str):
        if type(name) is not str or not name.strip():raise ValueError('文件名必须是非空字符串。')
        self._columns,self._rows=_parse(raw,name)
        self._raw=raw
        self._sha=sha256(raw).hexdigest()
        self._name=name
        self._id=uuid4().hex

    @property
    def id(self):return self._id

    def info(self):
        return dict(id=self.id,name=self._name,sha=self._sha,columns=list(self._columns),rows=[list(row) for row in self._rows])

    def evaluate(self,target:int,source:int,value_col:int,unit_col:int|None,hidden_col:int|None,budget:int,claim:str):
        _index(target,len(self._rows),'目标行');_index(source,len(self._rows),'证据行')
        _index(value_col,len(self._columns),'数值列')
        if unit_col is not None:
            _index(unit_col,len(self._columns),'单位列')
            if unit_col==value_col:raise ValueError('数值列和单位列不能相同。')
        identity=tuple(i for i in range(len(self._columns)) if i!=value_col and i!=unit_col)
        if not identity:raise ValueError('至少需要一列必需身份或条件，不能只选择数值和单位。')
        if hidden_col is not None:
            _index(hidden_col,len(self._columns),'隐藏条件列')
            if hidden_col not in identity:raise ValueError('只能隐藏必需身份/条件列，不能隐藏数值或单位。')
        if type(budget) is not int or budget<0:raise ValueError('预算必须是非负整数，不能用布尔值。')
        if type(claim) is not str:raise ValueError('提交值claim必须是字符串。')
        task=dict(table_id=self.id,sha=self._sha,target=target,value_col=value_col,unit_col=unit_col,
                  identity_columns=list(identity),hidden_col=hidden_col,
                  target_conditions={self._columns[i]:(None if i==hidden_col else self._rows[target][i]) for i in identity})
        citations=[];events=['宿主根据目标行和列选择锁定任务；行列均从0开始。'];calls=cost=0
        def cite(row,col,kind,raw=None):
            citations.append(dict(table_id=self.id,sha=self._sha,row=row,col=col,column=self._columns[col],
                                  raw=self._rows[row][col] if raw is None else raw,kind=kind))
        def finish(status,reason):
            events.append(reason)
            return dict(status=status,reason=reason,calls=calls,cost=cost,events=list(events),task=task,
                        citations=list(citations),claim=claim,source=source)
        for col in identity:
            if col!=hidden_col:cite(target,col,'target_condition')
            if source!=target or col!=hidden_col:cite(source,col,'source_condition')
        if hidden_col is not None:
            if budget==0:return finish('INCOMPLETE','目标条件尚未读取且预算为0，不能从缺失推定条件成立。')
            # Actual controlled reread: reparse immutable original bytes, not a
            # supplied claim or a value copied from the proposed source row.
            _,reopened=_parse(self._raw,self._name)
            recovered=reopened[target][hidden_col];calls+=1;cost+=1
            cite(target,hidden_col,'reread',recovered)
            task['target_conditions'][self._columns[hidden_col]]=recovered
            events.append(f'用1次调用、1费用单位重读目标行{target}列{hidden_col}的冻结原始单元格。')
        wanted=tuple(self._rows[target][col] for col in identity)
        supplied=tuple(self._rows[source][col] for col in identity)
        if any(_missing(v) for v in wanted+supplied):return finish('INCOMPLETE','目标或证据的必需身份/条件有空值或未知标记；重读不能补造缺失。')
        if wanted!=supplied:return finish('INCOMPLETE','证据行与宿主目标行的必需身份/条件不同；即使数值相同也不能跨组作证。')
        for row in sorted(set((target,source))):
            cite(row,value_col,'measurement')
            if unit_col is not None:cite(row,unit_col,'unit')
        target_value=_value(self._rows[target][value_col]);source_value=_value(self._rows[source][value_col])
        if target_value is None or source_value is None:return finish('INCOMPLETE','目标或证据值缺失，或使用不支持的数字格式/精度，不能作为有效答案。')
        if unit_col is not None and any(_missing(self._rows[row][unit_col]) for row in (target,source)):
            return finish('INCOMPLETE','已选单位列但单位缺失，不能假定单位。')
        unit=self._rows[target][unit_col] if unit_col is not None else None
        for index,row in enumerate(self._rows):
            key=tuple(row[col] for col in identity)
            if any(_missing(v) for v in key) or key!=wanted:continue
            if _missing(row[value_col]) or (unit_col is not None and _missing(row[unit_col])):
                for col in identity:cite(index,col,'incomplete_condition')
                cite(index,value_col,'incomplete_value')
                if unit_col is not None:cite(index,unit_col,'incomplete_unit')
                return finish('INCOMPLETE','同一完整身份/条件下存在缺值或缺单位的记录，不能忽略同组部分信息；重读不能补造真实缺失。')
            actual=_value(row[value_col]);actual_unit=row[unit_col] if unit_col is not None else None
            if actual is None or actual!=target_value or actual_unit!=unit:
                cite(index,value_col,'counterevidence')
                if unit_col is not None:cite(index,unit_col,'counterevidence_unit')
                return finish('CONFLICT','同一身份/条件下存在不同或无法消歧的值或单位，拒绝完成；本工具不做单位换算。')
        answer=_value(claim)
        if answer is None or answer!=source_value:return finish('OUTPUT_MISMATCH','提交值与实际证据原值不一致；只允许精确普通十进制等值或原样文本。')
        return finish('COMPLETE','身份/条件、所选单位和原值证据一致，提交值通过精确核对。')
