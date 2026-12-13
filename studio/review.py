"""The local operator controls this workspace. Candidate text never supplies source receipts."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
import re
from pathlib import Path
from uuid import uuid4

from omniagent.contracts import REGISTRY, field_value
from omniagent.evaluate import check_untrusted
from omniagent.host import canonical
from omniagent.runner import Action, run
from omniagent.validators import normalize
from .pdf import pages_from_bytes, select_words, rect

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT/'examples'/'real_conditions'
DEMO_SHA = '82e8191fa8719153b51be2821ab6e180df32818278c4e3a38bcf1af4750ea040'
FIELDS = ('rate','light','donor_added')


def rate_token(page, box):
    """Require a standalone decimal and check adjacent words outside the selection."""
    chosen = select_words(page, box)
    if len(chosen) != 1:
        return None
    w = chosen[0]
    if not re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?", w['text']):
        return None
    height = w['bottom'] - w['top']
    for n in page['words']:
        if n is w or min(n['bottom'],w['bottom']) <= max(n['top'],w['top']):
            continue
        gap = max(w['x0'] - n['x1'], n['x0'] - w['x1'])
        if gap > max(12, 1.3 * height):
            continue
        t = n['text']
        if (re.fullmatch(r"[eE×x*^±+−~≈<>≤≥.,–-]|[eE][+−-]?\d+|[⁰¹²³⁴⁵⁶⁷⁸⁹]+", t)
                or re.search(r"\d[eE×x*^][+−-]?$", t)
                or re.match(r"^[×x*^±.,+−–-]\d", t)
                or re.fullmatch(r"[0-9]+(?:[.,][0-9]*)?", t)):
            return None
    return w['text'].replace(',', '')


class Document:
    def __init__(self, raw, name):
        self.raw, self.name = raw, name
        self.digest = sha256(raw).hexdigest()
        self.pages = pages_from_bytes(raw)

    def info(self):
        return dict(name=self.name,sha=self.digest,count=len(self.pages),
                    sizes=[[p['width'],p['height']] for p in self.pages],
                    words=sum(len(p['words']) for p in self.pages))


def reviewed_rows(doc):
    """Reviewed annotations from 0.2.1 apply only to the exact source snapshot."""
    if doc.digest != DEMO_SHA:
        raise ValueError("示例文档版本不匹配，请按新文档导入。")
    records = json.loads((EXAMPLE/'sources/table4.json').read_text(encoding='utf-8'))['records']
    rows = []
    for experiment in dict.fromkeys(r['experiment'] for r in records):
        src = {r['field']:r for r in records if r['experiment']==experiment}
        row = dict(sample=src['rate']['sample'],experiment=experiment,unit=src['rate']['unit'],
                   notes=['表头文本层把 μ 识别为 m。单位已对照原页与 PMC 表 4 核实。'],
                   anchors={},origin='reviewed',id=experiment,confirmed=True)
        row.update({k:r['value'] for k,r in src.items()})
        table = doc.pages[11]['words']
        cell = next(w for w in table if w['text']==row['rate'] and w['top']>665)
        condition = next(w for w in table if 250<w['x0']<300 and abs(w['top']-cell['top'])<2)
        light = [w for w in doc.pages[2]['words'] if w['x0']>298 and 508<w['top']<526]
        for field,wordlist in (('rate',[cell]),('donor_added',[condition]),('light',light)):
            row['anchors'][field]=dict(doc=0,page=3 if field=='light' else 12,box=rect(wordlist))
        rows.append(row)
    return rows


class Workspace:
    def __init__(self,raw,name,demo=False):
        self.docs=[Document(raw,name)]
        self.id=uuid4().hex
        self.demo=demo
        self.rows=reviewed_rows(self.docs[0]) if demo else []
        self.detect(0)
        self.history=[]

    def detect(self,index):
        from .extract import extract
        for r in extract(self.docs[index].pages)[:100]:
            item=deepcopy(r)
            item.update(id=uuid4().hex, origin='auto',confirmed=False)
            for anchor in item['anchors'].values():
                anchor['doc']=index
            self.rows.append(item)

    def add_si(self,raw,name):
        if len(self.docs)>=4:
            raise ValueError("每篇正文最多附加 3 份补充材料。")
        if sha256(raw).hexdigest() in {d.digest for d in self.docs}:
            raise ValueError("材料已在当前工作区。")
        self.docs.append(Document(raw,name))
        try:
            self.detect(len(self.docs)-1)
        except Exception:
            self.rows=[r for r in self.rows if all(a['doc']<len(self.docs)-1 for a in r['anchors'].values())]
            self.docs.pop()
            raise

    def snippet(self,a):
        n,p=a['doc'],a['page']
        if type(n)!=int or not 0<=n<len(self.docs) or type(p)!=int or not 1<=p<=len(self.docs[n].pages):
            raise ValueError("找不到对应的文档或页码。")
        words=select_words(self.docs[n].pages[p-1],a['box'])
        if not words:
            raise ValueError("框选区域没有文字。请框住文字中心。")
        return ' '.join(w['text'] for w in words)

    def row(self,rid):
        for r in self.rows:
            if r['id']==rid:
                return r
        raise ValueError("请先选择实验记录。")

    def confirm(self, submitted):
        """Explicit operator annotation. It creates a new source, never silently edits a reference."""
        row={k:submitted.get(k) for k in ('sample','experiment','unit',*FIELDS)}
        for k in ('sample','experiment'):
            if type(row[k])!=str or not row[k].strip() or len(row[k])>240:
                raise ValueError("请填写样品和实验标识。")
            row[k]=row[k].strip()
        row.update(anchors={},origin='manual',confirmed=True,notes=[],id=uuid4().hex)
        if row['rate'] is None:
            raise ValueError("请填写速率并标注原文位置。")
        normalize('rate',row['rate'],row['unit'])
        for k in FIELDS:
            field_value(k,row[k],k)
            if row[k] is None:
                continue
            a=submitted.get('anchors',{}).get(k)
            if not a:
                raise ValueError("请为每个已填写的字段标注原页。")
            snippet=self.snippet(a)
            if k=='rate':
                if str(row[k]) != rate_token(self.docs[a['doc']].pages[a['page']-1], a['box']):
                    raise ValueError("速率与所选原文不一致。请框选包含该完整数字的原文。")
            row['anchors'][k]={f:a[f] for f in ('doc','page','box')}
        prior=self.row(submitted['id']) if submitted.get('id') else None
        if prior and prior['origin']=='reviewed':
            raise ValueError("请另建一条记录，已核示例不可覆盖。")
        if any(r is not prior and r['confirmed'] and r['sample']==row['sample'] and
               r['experiment']==row['experiment'] for r in self.rows):
            raise ValueError("相同样品下已有此实验，请选中原记录编辑或更改实验标识。")
        if prior:
            self.rows[self.rows.index(prior)]=row
        else:
            self.rows.append(row)
        return row

    def info(self):
        return dict(id=self.id,demo=self.demo,docs=[d.info() for d in self.docs],rows=self.rows)

    def proof(self,row,key):
        a=row['anchors'][key]
        digest=self.docs[a['doc']].digest
        excerpt=self.snippet(a)
        coord=','.join(str(round(x,3)) for x in a['box'])
        locator=f"pdf/{digest}/p{a['page']}/{coord}/{key}"
        rid=row['id']+'-'+key
        record=dict(locator=locator,sample=row['sample'],experiment=row['experiment'],
                    field=key,value=row[key],unit=row['unit'] if key=='rate' else None,status='active')
        group=dict(paper=self.docs[0].digest,revision='sha256',sample=row['sample'],experiment=row['experiment'])
        source=dict(paper=group['paper'],revision=group['revision'],source_revision=digest,records=[record])
        binding=dict(bid='b-'+rid,receipt_id=rid,locator=locator,group=group)
        evidence=dict(eid=rid,receipt_id=rid,locator=locator,binding_ids=[binding['bid']],
                      field=key,raw=row[key],normalized=normalize(key,row[key],record['unit'])[0],
                      unit=record['unit'],status='active')
        return dict(sources={rid:source},bindings=[binding],evidence=[evidence]),dict(
            **a,field=key,excerpt=excerpt[:600],source_revision=digest,experiment=row['experiment'])

    def evaluate(self,rid,mode,budget,other=None,rate=None,donor=False):
        if mode not in ('same','mixed','gap') or type(budget)!=int or budget not in (0,1) or type(donor)!=bool:
            raise ValueError("核验参数不合法。")
        row=self.row(rid)
        pick=self.row(other) if mode=='mixed' else row
        if not row['confirmed'] or not pick['confirmed']:
            raise ValueError("自动候选需先核对原页并确认。")
        if mode=='mixed' and row['id']==pick['id']:
            raise ValueError("请选择另一组记录的速率。")
        group=(self.docs[0].digest,'sha256',row['sample'],row['experiment'])
        task=dict(schema=1,domain='research',task_id='paper-review',
                  scope=dict(paper=group[0],revision=group[1],sample=row['sample']),
                  group_by=['paper','revision','sample','experiment'],required=list(FIELDS),
                  validators={k:REGISTRY[k] for k in FIELDS},allowed_tools=['read_structured'],
                  filters={'donor_added':donor},budget=dict(calls=budget,cost_units=budget,timeout_ms=5000))
        bundle=dict(task=deepcopy(task),bindings=[],evidence=[])
        sources,anchors={},{}
        for k in FIELDS:
            src=pick if k=='rate' else row
            if src[k] is None or (mode=='gap' and k=='light'):
                continue
            payload,anchors[k]=self.proof(src,k)
            sources.update(payload['sources'])
            for name in ('bindings','evidence'):
                bundle[name]+=payload[name]
        if rate is not None and mode=='same':
            original=check_untrusted(bundle,sources,expected_task=task)
            if original.status=='COMPLETE':
                claims=[asdict(c) for c in original.claims]
                for claim in claims:
                    claim['eids']=list(claim['eids'])
                    if claim['field']=='rate':
                        claim['normalized_value']=normalize('rate',rate,row['unit'])[0]
                bundle['proposed_claims']=claims
        opened=[]
        workspace=self
        class ReadPage:
            def execute(self,action):
                payload,anchor=workspace.proof(row,'light')
                opened.append(anchor)
                return dict(status='ok',payload=payload)
        actions=()
        if mode=='gap' and row['light'] is not None:
            ref=row['anchors']['light']
            actions=(Action('read-methods','read_structured',canonical(dict(doc=ref['doc'],page=ref['page'])),
                            (group,),('light',),'value',1,5000),)
        result=run(bundle,sources,actions,ReadPage(),expected_task=task)
        packet=dict(decision=asdict(result.decision),mode=mode,budget=budget,initial=anchors,opened=opened,
                    calls=result.calls,cost=result.cost_units,elapsed=round(result.elapsed_ms,2),
                    events=[json.loads(e) for e in result.events],task=task,record=rid,caption=row['experiment'],
                    other=pick['id'],submitted=rate)
        self.history=(self.history+[packet])[-30:]
        return packet
