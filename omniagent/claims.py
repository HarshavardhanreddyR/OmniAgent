"""Extract editable candidates and replay them against one selected snapshot."""
import csv
from io import StringIO
import json
import re
from urllib.request import Request, urlopen
from . import Table, audit

UNIT = re.compile(r'^(?:unit|units|单位|币种|currency)$', re.I)
VALUE = re.compile(r'准确率|accuracy|金额|amount|数值|分数|收入|产量|销量|速率|速度|延迟|value|score|p95|latency|throughput|revenue|rate|结果|指标值', re.I)
NUMBER = re.compile(r'(?<![a-zA-Z0-9.,+\-])([+-]?\d+(?:\.\d+)?)(?![a-zA-Z0-9]|[.,]\d)')
CITE = re.compile(r'\[\s*([^\]]*)\]|【([^】]*)】|(?<![A-Za-z0-9])(R\d+)\b')


# An exact point comparator cannot decide negations, ranges or predictions.
QUALIFIER = re.compile(
    r'不|非|没|未|无论|除外|排除|否认|低于|高于|大于|小于|超过|至少|至多|少于|多于|'
    r'\d\s*%?\s*[-–—至到]\s*\d|目标|预期|期望|计划|置信|区间|范围|假定|标准差|误差|提升了|增长了|'
    r'\b(target|goal|confidence|interval|desired|hypothetical|projected|threshold|range|aim)\b|'
    r'近似|约|接近|预计|预测|可能|假设|能否|是否|显著|左右|以内|以上|以下|最多|最少|'
    r'[<>≠≤≥≈±~～?？]|'
    r"\b(?:not|never|no|non|except|without|above|below|under|over|exceeds?|greater|less|"
    r"higher|lower|more|fewer|at least|at most|around|about|approximately|roughly|estimated|"
    r"between|might|could|would|expected|up to)\b|n['’]t\b", re.I)
METRICS = (r'准确率|accuracy',r'精确率|precision',r'召回率|recall',r'吞吐量|throughput',r'P95',r'P99',r'F1(?:-score)?')


def needs_review(c, metric):
    statement = c.get('text','')
    if QUALIFIER.search(statement) or QUALIFIER.search(c.get('context','')):
        return True
    for pattern in METRICS:
        if re.search(pattern,metric,re.I):
            return any(re.search(other,statement,re.I) for other in METRICS if other != pattern)
    return False


def suggest(src):
    cols = src['columns']
    unit = next((i for i, c in enumerate(cols) if UNIT.search(c)), None)
    value = next((i for i, c in enumerate(cols) if VALUE.search(c) and i != unit), None)
    if value is None:
        value = next(i for i in reversed(range(len(cols))) if i != unit)
    return dict(value=value, unit=unit, keys=[i for i in range(len(cols)) if i not in (value, unit)])


def exact_statement(candidate, metric):
    """Only simple point statements are eligible for automatic textual matches."""
    rest = CITE.sub(' ', candidate.get('text',''))
    if not rest or candidate.get('text') == '手动补录':
        return True
    if not candidate.get('explicit') and not candidate.get('ref'):
        # The second point in a comparison can have row support. The relation cannot.
        rest = re.sub(r'^优于\s*','',rest)
    for term in sorted([metric, *candidate['cells']], key=len, reverse=True):
        if term:
            rest=re.sub(re.escape(term), ' ', rest, count=1, flags=re.I)
    for pattern in METRICS:
        if re.search(pattern,metric,re.I):
            rest=re.sub(pattern,' ',rest,flags=re.I)
    rest=re.sub(r'达到了?|实测|录得|测得|显示|结果|数值|等于|为|是|的|在|上|中|数据集|版本|条件|模型|于|测试结果', ' ',rest)
    rest=re.sub(r'\b(?:is|was|of|the|a|on|at|in|with|achieved|reached|measured|scored|has|an|for|dataset|version)\b',' ',rest,flags=re.I)
    return not re.sub(r'[\s。.!:：=·*()（）/|#，,]','',rest)


def _positions(values, s):
    for v in sorted(values, key=len, reverse=True):
        if not v or len(v)>128:
            continue
        match = re.search(r'(?<![A-Za-z0-9])'+re.escape(v)+r'(?![A-Za-z0-9])', s, re.I)
        if match:
            yield match.start(), v


def _parts(text):
    for n, line in enumerate(text.splitlines(), 1):
        for sentence in re.split(r'(?<=[。！？；;])|(?<=\.)\s+', line):
            context = ''
            for part in re.split(r'[,，](?!\d)|(?<=%)\s+(?:and|vs)\s+', sentence):
                if part.strip():
                    yield n, context, part.strip()
                    context += ' '+part.strip()


def extract_claims(src, text, rule=None):
    if len(text)>100000:
        raise ValueError('每次提取限 10 万字符。')
    rule = rule or suggest(src)
    cols, rows = src['columns'], src['rows']
    keys, val, unit = rule['keys'], rule['value'], rule['unit']
    vocab = [{row[i] for row in rows} for i in range(len(cols))]
    candidates, unparsed = [], []
    percent = any(x.endswith('%') for x in vocab[val])
    for line, prev, part in _parts(text):
        if len(candidates)+len(unparsed) >= 500:
            raise ValueError('片段超过 500 个，请分段处理。')
        if len(part)>2000:
            raise ValueError('单个片段超过 2,000 字，请分行。')
        refs = list(CITE.finditer(part))
        stub = CITE.sub(' ',part)
        cells = ['']*len(cols)
        for i in keys:
            found = list(_positions(vocab[i], stub))
            if not found and re.search('dataset|数据集|评测集|split|环境|environment',cols[i],re.I):
                found = list(_positions(vocab[i],prev[-300:]))
            if len(found)==1:
                cells[i] = found[0][1]
                stub = re.sub(r'(?<![A-Za-z0-9])'+re.escape(cells[i])+r'(?![A-Za-z0-9])',' ', stub, flags=re.I)
        if unit is not None:
            u = [v for v in vocab[unit] if v and re.search(r'(?<![A-Za-z])'+re.escape(v)+r'(?![A-Za-z])',stub)]
            if len(u)==1:
                cells[unit] = u[0]
            else:
                m = re.search(r'%|‰|\b(?:ms|s|USD|CNY|EUR)\b', stub)
                cells[unit] = m[0] if m else ''
        stub = re.sub(re.escape(cols[val]), ' ', stub, flags=re.I)
        nums = list(NUMBER.finditer(stub))
        if len(nums)!=1 or len(refs)>1:
            unparsed.append(dict(line=line, text=part, reason='需人工拆分或补录'))
            continue
        m=nums[0]
        cells[val] = m[1] + ('%' if (percent or unit is None) and stub[m.end():].lstrip().startswith('%') else '')
        ref = next((v.strip() for v in refs[0].groups() if v is not None), '') if refs else ''
        candidates.append(dict(line=line, text=part, context=prev[-300:], cells=cells, ref=ref, explicit=bool(refs)))
    return dict(rule=rule, candidates=candidates, unparsed=unparsed)


def _table(cols, rows):
    out = StringIO(newline='')
    csv.writer(out).writerows([cols, *rows])
    return Table(out.getvalue().encode('utf8'), 'snapshot.csv')


def review(src, rule, candidates):
    cols = src['columns']
    table = _table(cols, src['rows'])
    ref_col = 'OA_reference'
    while ref_col.casefold() in {s.strip().casefold() for s in cols}:
        ref_col += '_'
    keys, value, unit = rule['keys'], rule['value'], rule['unit']
    result = [None]*len(candidates)
    for explicit in (False, True):
        group = [(i,c) for i,c in enumerate(candidates) if bool(c.get('explicit') or c['ref'])==explicit]
        if not group:
            continue
        if any(len(c['cells'])!=len(cols) or not all(type(s) is str for s in [*c['cells'], c['ref']]) for _,c in group):
            raise ValueError('请重新提取并确认字段。')
        answers = _table(cols+([ref_col] if explicit else []),
                         [c['cells']+([c['ref']] if explicit else []) for _,c in group])
        checked = audit(table, answers, keys=[[i,i] for i in keys], value=[value,value],
                        unit=None if unit is None else [unit,unit], citation=len(cols) if explicit else None)
        for (i,c),r in zip(group, checked['rows']):
            if needs_review(c, cols[value]):
                r.update(status='INCOMPLETE', code='SEMANTIC_REVIEW', suggestion=None,
                         reason='原文含否定、比较、限定词或其他指标。单点数值无法判断这句话，请人工核对原文。')
            elif r['status']=='COMPLETE' and (not explicit or not c.get('confirmed')) and not exact_statement(c, cols[value]):
                r.update(status='INCOMPLETE', code='SEMANTIC_REVIEW', suggestion=None,
                         reason='句子还有未解析的限定内容。请对照原文，确认所选字段是否表达原意。')
            elif c.get('model_proposal') and not c.get('confirmed') and r['status']=='COMPLETE':
                r.update(status='INCOMPLETE', code='CANDIDATE_REVIEW', suggestion=None,
                         reason='模型提取的候选需要人工核对原文和字段。')
            elif not explicit and r['status']=='COMPLETE':
                r.update(code='SUPPORTED', status='SUPPORTED', reason='仅所列单点字段找到支持记录。原文没有引用，不核实比较关系或原始引用。')
            r.update(index=i)
            result[i]=r
    return result


def local_candidates(src, text, rule, engine, model):
    """Loopback-only optional extraction. No remote fallback or auto-accept."""
    endpoint={'ollama':'http://127.0.0.1:11434/v1/chat/completions',
              'vllm':'http://127.0.0.1:8000/v1/chat/completions'}[engine]
    prompt='只返回 JSON 数组，每项包含 line(1基行号),text(原文片段),cells(逐列字符串，缺失填空串),ref(如R1，没有则空串)。不得推测。列顺序 '+json.dumps(src['columns'],ensure_ascii=False)+'\n'+text
    data=json.dumps(dict(model=model,messages=[dict(role='user',content=prompt)],temperature=0)).encode()
    try:
        with urlopen(Request(endpoint,data,{'Content-Type':'application/json'}),timeout=60) as response:
            answer=json.load(response)['choices'][0]['message']['content']
        items=json.loads(answer)
        if not isinstance(items,list) or len(items)>500:
            raise ValueError()
        for c in items:
            if not isinstance(c,dict) or set(c) != {'line','text','cells','ref'}:
                raise ValueError()
            if (type(c['line']) is not int or c['line']<1 or not c['text']
                    or c['text'] not in text.splitlines()[c['line']-1] or not isinstance(c['cells'],list)):
                raise ValueError()
            # Model advice must never supply the original citation.
            refs = list(CITE.finditer(c['text']))
            c['ref'] = next((v.strip() for v in refs[0].groups() if v is not None), '') if len(refs)==1 else ''
            c['explicit'] = bool(refs)
            c['context'] = text.splitlines()[c['line']-1]
            c['model_proposal'] = True
        review(src,rule,items)
        return dict(rule=rule,candidates=items,unparsed=[dict(line=0,text=text,reason='模型提取不保证覆盖，请核对全文')])
    except Exception as e:
        raise ValueError('本机模型未响应或输出格式无法复核。可改用离线规则。') from e
