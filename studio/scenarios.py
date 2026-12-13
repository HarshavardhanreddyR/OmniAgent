"""Local scenario catalog and operator-selected tasks for structured evidence."""
import csv
import json
from collections import OrderedDict
from io import StringIO
from pathlib import Path
from uuid import uuid4

from .tables import Table

ROOT = Path(__file__).parent / 'cases'
CASES = {c['key']: c for c in json.loads((ROOT/'index.json').read_text('utf8'))}
TABLES = OrderedDict()


def capture(work, records):
    """Transcribe literal PDF selections. The human chooses how to group fields."""
    if not isinstance(records, list) or not 1 <= len(records) <= 100:
        raise ValueError('请先框选一至一百条记录。')
    stream = StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerow(['对象', '条件', '指标', '原文值'])
    refs = []
    for row in records:
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError('每行须有四个原文框。')
        group = []
        for a in row:
            text = work.snippet(a)
            group.append(dict(doc=a['doc'], page=a['page'], box=a['box'], text=text,
                              sha=work.docs[a['doc']].digest, name=work.docs[a['doc']].name))
        refs.append(group)
        writer.writerow([cell['text'] for cell in group])
    return Table(stream.getvalue().encode(), 'PDF 人工摘录.csv'), refs


def handle(path, args, raw, name, sessions):
    key = args.get('case')
    refs = None
    if path == 'case':
        if key not in CASES:
            raise ValueError('没有这项示例。')
        table = Table((ROOT/(key+'.csv')).read_bytes(), CASES[key]['name']+'.csv')
    elif path == 'upload':
        table = Table(raw, name)
    elif path == 'capture':
        work = sessions.get(args.get('id'))
        if work is None:
            raise ValueError('请重新导入原文。')
        table, refs = capture(work, json.loads(raw))
    else:
        tid = args.get('table')
        if tid not in TABLES:
            raise ValueError('会话已失效，请重新打开表格。')
        TABLES.move_to_end(tid)
        table, refs, tasks = TABLES[tid]
        if path == 'batch':
            from .batch import audit
            payload = json.loads(raw)
            claims = TABLES.get(payload.pop('claims', None))
            if not claims:
                raise ValueError('请重新加载两张表格。')
            return audit(table, claims[0], **payload)
        if path == 'info':
            return dict(**table.info(), refs=refs)
        data = json.loads(raw)
        if path == 'lock' and isinstance(data, dict) and set(data) == {
                'target','value_col','unit_col','hidden_col','budget'}:
            task_id = uuid4().hex
            tasks[task_id] = data
            if len(tasks) > 30:
                tasks.popitem(last=False)
            return dict(task_id=task_id)
        if path == 'verify' and isinstance(data, dict) and set(data)=={'task_id','source','claim'}:
            task = tasks.get(data['task_id'])
            if task is None:
                raise ValueError('请先固定目标及条件。')
            result = table.evaluate(**task, source=data['source'], claim=data['claim'])
            result['selection'] = task
            if refs:
                for c in result['citations']:
                    c['pdf'] = refs[c['row']][c['col']]
            return result
        raise ValueError('核验仅接收已固定的任务、证据行和提交值。')
    TABLES[table.id] = table, refs, OrderedDict()
    while len(TABLES) > 12:
        TABLES.popitem(last=False)
    return dict(**table.info(), refs=refs)
