"""Local document readers. Preserve positions and original byte digests."""
import csv
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

MAX_FILE = 32 * 1024**2


def _cell(v):
    if v is None:
        return ''
    if isinstance(v, float):
        return format(Decimal(str(v)), 'f').removesuffix('.0')
    return str(v)


def _sheet(label, records):
    rows, lines = [], []
    for number, record in records:
        values = [_cell(v) for v in record]
        if not any(v.strip() for v in values):
            continue
        if len(values) > 32 or len(rows) > 2000:
            raise ValueError('每个表限 32 列、2,000 条记录，请拆分。')
        rows.append(values)
        lines.append(number)
    if not rows:
        return None
    cols = rows.pop(0)
    lines.pop(0)
    if not all(c.strip() for c in cols) or len({c.strip().casefold() for c in cols}) != len(cols):
        raise ValueError('列名不可为空或重复。')
    if any(len(r) != len(cols) for r in rows):
        raise ValueError('各行列数不一致。')
    return dict(sheet=label, columns=cols, rows=rows, lines=lines, text='')


def _text(s, label=''):
    return dict(sheet=label, columns=[], rows=[], lines=[], text=s)


def _physical_rows(reader):
    start = 1
    for row in reader:
        yield start, row
        start = reader.line_num + 1


def _json_table(data):
    if isinstance(data, dict):
        data = data.get('records', [data])
    if not isinstance(data, list) or not data or not all(isinstance(d, dict) for d in data):
        raise ValueError('JSON 需要对象数组或 records 数组。')
    cols = list(dict.fromkeys(k for d in data for k in d))
    if any(isinstance(v, (dict, list)) for d in data for v in d.values()):
        raise ValueError('请将嵌套对象展开为表格。')
    return _sheet('记录', enumerate([cols, *[[d.get(k) for k in cols] for d in data]]))


def _markdown(text):
    lines = text.splitlines()
    def cells(s):
        return [c.strip() for c in s.strip().strip('|').split('|')]
    for i in range(1, len(lines)):
        if '|' in lines[i] and all(re.fullmatch(':?-{3,}:?', x) for x in cells(lines[i])):
            rows = [(i, cells(lines[i-1]))]
            for n in range(i+1, len(lines)):
                if '|' not in lines[n]:
                    break
                rows.append((n+1, cells(lines[n])))
            if len(rows) > 1:
                yield _sheet(f'表 {i}', rows)


def _ocr(img):
    import numpy
    from rapidocr_onnxruntime import RapidOCR
    if img.width * img.height > 16_000_000:
        raise ValueError('图片超过 1600 万像素。')
    lines, _ = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)(numpy.asarray(img.convert('RGB')))
    return '\n'.join(item[1] for item in lines or [])


def _read(raw, ext):
    stream = BytesIO(raw)
    if ext in ('.xlsx', '.docx'):
        with ZipFile(stream) as z:
            if sum(i.file_size for i in z.infolist()) > 96 * 1024**2:
                raise ValueError('解压后超过 96 MiB。')
    if ext == '.xlsx':
        import openpyxl
        wb = openpyxl.load_workbook(stream, read_only=True, data_only=False, keep_links=False)
        def row(cells):
            for c in cells:
                if c.data_type in ('f', 'e'):
                    raise ValueError('请先将公式或错误格核对后粘贴为值。')
                if isinstance(c.value, (int, float)) and '%' in c.number_format:
                    yield format((Decimal(str(c.value))*100).normalize(), 'f')+'%'
                else:
                    yield c.value
        try:
            for s in wb:
                yield _sheet(s.title, ((n, row(r)) for n, r in enumerate(s.rows, 1)))
        finally:
            wb.close()
    elif ext == '.xls':
        import xlrd
        for s in xlrd.open_workbook(file_contents=raw).sheets():
            yield _sheet(s.name, ((i+1, s.row_values(i)) for i in range(s.nrows)))
    elif ext == '.docx':
        from docx import Document
        d = Document(stream)
        yield _text('\n'.join(p.text for p in d.paragraphs))
        for i, t in enumerate(d.tables):
            yield _sheet(f'表 {i+1}', enumerate(([c.text for c in r.cells] for r in t.rows), 1))
    elif ext in ('.db', '.sqlite', '.sqlite3'):
        db = sqlite3.connect(':memory:')
        try:
            db.deserialize(raw)
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            for (name,) in db.execute("select name from sqlite_schema where type='table' and name not like 'sqlite_%' and sql not like 'CREATE VIRTUAL%' order by name"):
                cur = db.execute('select * from "' + name.replace('"','""') + '" limit 2001')
                yield _sheet(name, enumerate([[c[0] for c in cur.description], *cur]))
        finally:
            db.close()
    elif ext == '.pdf':
        import pdfplumber
        with pdfplumber.open(stream) as pdf:
            if len(pdf.pages) > 100:
                raise ValueError('报告导入最多 100 页。请拆分或使用原文工作区。')
            for i, p in enumerate(pdf.pages, 1):
                txt = p.extract_text()
                label = f'第 {i} 页'
                if not txt.strip():
                    if p.width*p.height > 3_800_000:
                        raise ValueError('扫描页过大，请缩小后导入。')
                    txt = _ocr(p.to_image(resolution=144).original)
                    label += ' OCR 待确认'
                yield _text(txt, label)
                for j, t in enumerate(p.extract_tables(), 1):
                    try:
                        yield _sheet(f'{label} 表 {j}', enumerate(t, 1))
                    except ValueError:
                        continue  # Retain page text for complex tables.
    elif ext in ('.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff'):
        from PIL import Image
        with Image.open(stream) as img:
            yield _text(_ocr(img), 'OCR 待确认')
    else:
        s = raw.decode('utf-8-sig')
        if ext in ('.csv', '.tsv'):
            reader = csv.reader(StringIO(s, newline=''), delimiter='\t' if ext == '.tsv' else ',', strict=True)
            yield _sheet('', _physical_rows(reader))
        elif ext in ('.json', '.jsonl'):
            def unique(pairs):
                if len(dict(pairs)) != len(pairs):
                    raise ValueError('JSON 含重复键。')
                return dict(pairs)
            def load(x):
                return json.loads(x, parse_float=str, object_pairs_hook=unique)
            yield _json_table(load(s) if ext == '.json' else [load(x) for x in s.splitlines()])
        elif ext in ('.md', '.markdown', '.txt', '.log'):
            yield _text(s)
            yield from _markdown(s)
        else:
            raise ValueError('不支持此文件类型。')


def read_file(raw: bytes, name: str) -> list[dict]:
    if not raw or len(raw) > MAX_FILE:
        raise ValueError('文件为空或超过 32 MiB。')
    items = []
    digest = sha256(raw).hexdigest()
    try:
        for d in _read(raw, Path(name).suffix.lower()):
            if d and (d['rows'] or d['text'].strip()):
                if len(items) >= 120:
                    raise ValueError('一个文件最多导入 120 个工作表或页面。')
                items.append(dict(d, name=name, sha=digest))
    except ImportError as e:
        raise ValueError(f'缺少 {e.name}，请安装 studio 或 ocr 可选依赖。') from e
    except ValueError:
        raise
    except Exception as e:
        raise ValueError('无法读取，请检查文件格式和内容。') from e
    if not items:
        raise ValueError('未读取到有效数据。')
    if len(json.dumps(items, ensure_ascii=False).encode()) > 16*1024**2:
        raise ValueError('解析结果超过 16 MiB，请拆分。')
    return items
