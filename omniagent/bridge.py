"""Shared local connector operations. Exploratory checks are not host gates."""
import csv
from hashlib import sha256
from io import StringIO
import json
import re

from . import Table, EvidenceVerifier, audit
from .tables import MAX_BYTES, MAX_ROWS

VERSION = '0.6.0'
MAX_REQUEST = 8 * MAX_BYTES
TOOLS = ('verify_claim', 'verify_report', 'find_evidence', 'compare_tables',
         'explain_mismatch', 'export_audit_report')


def dumps(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def loads(raw):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:raise ValueError('重复JSON字段：' + key[:80])
            out[key] = value
        return out
    if len(raw) > MAX_REQUEST:raise ValueError('请求最多8MiB。')
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('禁止非有限JSON数值。')))


def _csv(columns, rows):
    out = StringIO(newline=''); writer = csv.writer(out)
    writer.writerow(columns); writer.writerows(rows)
    return out.getvalue().encode('utf-8')


def _md_cells(line):
    line = line.strip()
    if line.startswith('|'):line = line[1:]
    if line.endswith('|') and not line.endswith('\\|'):line = line[:-1]
    # Only escaped pipe/backslash are decoded. Other escapes retain their text.
    return [re.sub(r'\\([|\\])', r'\1', cell).strip()
            for cell in re.split(r'(?<!\\)\|', line)]


def read_tables(raw, name):
    """CSV/TSV/Markdown with physical 1-based data-line locators."""
    if type(raw) is not bytes or not raw or len(raw) > MAX_BYTES:
        raise ValueError('输入须为非空且不超过1MiB的bytes。')
    text = raw.decode('utf-8-sig')
    if name.casefold().endswith(('.md', '.markdown')):
        lines = text.splitlines(); tables = []; i = 0; fenced = False
        while i < len(lines)-1:
            if lines[i].lstrip().startswith(('```','~~~')):
                fenced = not fenced; i += 1; continue
            header = _md_cells(lines[i])
            rule = _md_cells(lines[i+1])
            if (fenced or '|' not in lines[i] or len(header) != len(rule)
                    or not all(re.fullmatch(r':?-{3,}:?', cell) for cell in rule)):
                i += 1; continue
            rows = []; positions = []; i += 2
            while i < len(lines) and lines[i].strip() and '|' in lines[i]:
                rows.append(_md_cells(lines[i])); positions.append(i+1); i += 1
                if len(rows) > MAX_ROWS:raise ValueError('Markdown表超过2000行。')
            table = Table(_csv(header, rows), name+'.csv')
            tables.append(dict(table=table, lines=positions, name=name, sha=sha256(raw).hexdigest()))
        if not tables:raise ValueError('未发现带表头分隔行的结构化Markdown表。')
        return tables
    if name.casefold().endswith(('.csv','.tsv')):
        table = Table(raw, name)
        reader = csv.reader(StringIO(text, newline=''), delimiter='\t' if name.casefold().endswith('.tsv') else ',')
        next(reader); positions = []
        while True:
            start = reader.line_num + 1
            try:next(reader)
            except StopIteration:break
            positions.append(start)
        return [dict(table=table, lines=positions, name=name, sha=sha256(raw).hexdigest())]
    # Optional format intake is supplied by the product layer. Import lazily;
    # structured CSV/Markdown never depends on it or a third-party package.
    from .intake import read_file
    results = []
    for item in read_file(raw, name):
        if item['columns'] and item['rows']:
            results.append(dict(table=Table(_csv(item['columns'], item['rows']),name+'.csv'),
                                lines=item['lines'], name=name, sha=item['sha']))
    if not results:raise ValueError('文件没有可核验的结构化表格。')
    return results


def _input(blob):
    if type(blob) is not dict or set(blob) - {'name','text','table'} or not {'name','text'} <= set(blob):
        raise ValueError('表输入必须是{name,text,table?}，不接受路径或URL。')
    if type(blob['name']) is not str or type(blob['text']) is not str:
        raise ValueError('name/text必须是字符串。')
    if len(blob['text']) > MAX_BYTES:raise ValueError('表文本最多1MiB。')
    tables = read_tables(blob['text'].encode('utf-8'), blob['name'])
    index = blob.get('table',0)
    if type(index) is not int or not 0 <= index < len(tables):raise ValueError('table必须是有效0基表索引。')
    return tables[index]


def _fields(request, required, optional=()):
    if type(request) is not dict or set(request)-set(required)-set(optional) or set(required)-set(request):
        raise ValueError('请求字段必须为'+','.join(required)+'；可选'+','.join(optional)+'。')


def locate(result, source, claims):
    result['files'] = {'source':dict(name=source['name'],sha=source['sha']),
                       'claims':dict(name=claims['name'],sha=claims['sha'])}
    for row in result['rows']:
        row['line'] = claims['lines'][row['index']]
        row['file'] = claims['name']
        row['source_line'] = source['lines'][row['source']] if row['source'] is not None else None
        row['suggestion_line'] = source['lines'][row['suggestion']] if row['suggestion'] is not None else None
    result['allowed'] = all(row['status']=='COMPLETE' for row in result['rows'])
    return result


class Bridge:
    def __init__(self, policy=None):
        self.verifier = None
        if policy is not None:
            _fields(policy, ('source','keys','value','unit','expected'), ('citation',))
            src = _input(policy['source'])
            self.verifier = EvidenceVerifier(src['table'], **{key:policy[key] for key in policy if key!='source'})

    def dispatch(self, name, request):
        if name not in TOOLS:raise ValueError('未知工具。')
        if len(dumps(request).encode('utf-8')) > MAX_REQUEST:raise ValueError('请求最多8MiB。')
        if name == 'verify_report':
            _fields(request, ('records',))
            if self.verifier is None:raise ValueError('HOST_POLICY_REQUIRED：启动时须由宿主设置--config。')
            return self.verifier.verify(request['records'])
        if name == 'compare_tables':
            _fields(request, ('source','claims','keys','value'), ('unit','citation','overrides'))
            src, claims = _input(request['source']), _input(request['claims'])
            result = audit(src['table'],claims['table'],**{k:request[k] for k in request if k not in ('source','claims')})
            return locate(result,src,claims)
        if name in ('verify_claim','find_evidence'):
            _fields(request, ('source','record','keys','value'), ('unit','citation'))
            src = _input(request['source'])
            keys, value, unit = request['keys'], request['value'], request.get('unit')
            citation = request.get('citation','ref')
            record = request['record']
            # Validate schema through the host constructor before touching record.
            if type(record) is not dict or type(keys) is not list or any(type(k) is not str for k in keys):
                raise ValueError('record须为字典，keys须为字段名列表。')
            if any(k not in record for k in keys):raise ValueError('record缺少键字段。')
            expected = [{k:record[k] for k in keys}]
            validator = EvidenceVerifier(src['table'],keys=keys,value=value,unit=unit,expected=expected,citation=citation)
            if name == 'verify_claim':
                result = validator.verify([record]); result['scope']='single_claim_preview'
                return result
            columns = keys+[value]+([unit] if unit is not None else [])
            if set(record)!=set(columns) or any(type(v) is not str for v in record.values()):
                raise ValueError('搜索record只含所有keys、value及可选unit的字符串字段。')
            claims = Table(_csv(columns,[[record[k] for k in columns]]),'query.csv')
            info=src['table'].info()
            result=audit(src['table'],claims,keys=[[info['columns'].index(k),i] for i,k in enumerate(keys)],
                         value=[info['columns'].index(value),len(keys)],
                         unit=[info['columns'].index(unit),len(keys)+1] if unit is not None else None)
            return dict(found=result['rows'][0]['status']=='COMPLETE',
                        suggestion=result['rows'][0]['suggestion'],audit=result,scope='evidence_search')
        if name == 'explain_mismatch':
            _fields(request, ('audit',))
            rows = _rows(request['audit'])
            return dict(scope='explanation_of_supplied_audit', explanations=[
                {k:r.get(k) for k in ('index','code','status','reason','suggestion','line')} for r in rows])
        _fields(request, ('audit',), ('format',))
        return export(request['audit'], request.get('format','json'))


def _rows(result):
    if type(result) is not dict:raise ValueError('audit必须是对象。')
    if 'rows' not in result and type(result.get('audit')) is dict:result=result['audit']
    rows=result.get('rows')
    if type(rows) is not list or len(rows)>MAX_ROWS or any(type(r) is not dict for r in rows):
        raise ValueError('audit须包含最多2000条对象rows。')
    return rows


def export(result, format='json'):
    if format == 'json':content=dumps(result);mime='application/json'
    else:
        rows=_rows(result)
        if format == 'markdown':
            content='\n'.join(f"- {r.get('file','report')}:{r.get('line',r.get('index'))} "
                              f"{r.get('code',r.get('status'))}: {r.get('reason','')} "
                              f"建议原表行={r.get('suggestion')}" for r in rows);mime='text/markdown'
        elif format == 'csv':
            header=['index','file','line','status','code','reason','source','suggestion','suggestion_line']
            data=[]
            for r in rows:
                cells=[str(r.get(k,'')) for k in header]
                data.append(["'"+s if s.startswith(('=','+','-','@')) else s for s in cells])
            content=_csv(header,data).decode('utf-8');mime='text/csv'
        else:raise ValueError('format只允许json/markdown/csv。')
    return dict(content=content,mime=mime,scope='export_of_supplied_audit')
