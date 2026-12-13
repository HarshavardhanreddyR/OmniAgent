"""PDF points measured from the top left, pages numbered from 1."""
from io import BytesIO
from math import isfinite
import re
from threading import Lock
import unicodedata

_render_lock = Lock()
MAX_BYTES = 32 * 1024 * 1024


def pages_from_bytes(raw):
    if not raw.startswith(b"%PDF-") or len(raw) > MAX_BYTES:
        raise ValueError("请选择不超过 32 MB 的有效 PDF。")
    import pdfplumber
    try:
        pages = []
        with pdfplumber.open(BytesIO(raw)) as doc:
            if not 1 <= len(doc.pages) <= 120:
                raise ValueError("论文需包含 1 至 120 页。请拆分后导入。")
            for i, page in enumerate(doc.pages, 1):
                if not 0 < page.width <= 5000 or not 0 < page.height <= 5000:
                    raise ValueError("页面尺寸异常，请检查原始 PDF。")
                words = [{k:w[k] for k in ("text","x0","top","x1","bottom")}
                         for w in page.extract_words()]
                pages.append(dict(page=i,width=page.width,height=page.height,words=words))
                page.close()
        return pages
    except Exception as exc:
        if isinstance(exc, ValueError) and str(exc).startswith(("论文需", "页面尺寸")):
            raise
        raise ValueError("PDF 无法打开。请检查文件是否加密或损坏。") from exc


def render(raw, page):
    import pypdfium2 as pdfium
    with _render_lock, pdfium.PdfDocument(raw) as doc:
        if not 1 <= page <= len(doc):
            raise ValueError("页码超出范围")
        sheet = doc[page-1]
        bitmap = sheet.render(scale=min(1640/sheet.get_width(),2700/sheet.get_height(),4))
        try:
            buffer = BytesIO()
            bitmap.to_pil().convert("RGB").save(buffer, "PNG", compress_level=2)
            return buffer.getvalue()
        finally:
            bitmap.close()
            sheet.close()


def select_words(page, box):
    if not isinstance(box,list) or len(box)!=4 or any(type(v) not in (int,float) or not isfinite(v) for v in box):
        raise ValueError("标注坐标无效")
    x,y,r,b = box
    if not (0 <= x < r <= page['width']+.1 and 0 <= y < b <= page['height']+.1):
        raise ValueError("请在页面内选择有效范围")
    return [w for w in page["words"] if x <= (w['x0']+w['x1'])/2 <= r and y <= (w['top']+w['bottom'])/2 <= b]


def rect(words):
    return [min(w['x0'] for w in words),min(w['top'] for w in words),
            max(w['x1'] for w in words),max(w['bottom'] for w in words)]


def compact(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC',text).casefold())


def locate(pages, query, limit=80):
    needle = compact(query)
    if not needle:
        return []
    matches = []
    for page in pages:
        words = [w for w in page['words'] if 0<=w['x0']<w['x1']<=page['width']
                 and 0<=w['top']<w['bottom']<=page['height']]
        offsets, chunks = [], []
        for i,w in enumerate(words):
            t = compact(w['text'])
            offsets.extend([i]*len(t))
            chunks.append(t)
        text = ''.join(chunks)
        pos = text.find(needle)
        while pos >= 0:
            a,b = offsets[pos],offsets[pos+len(needle)-1]
            matches.append(dict(page=page['page'],box=rect(words[a:b+1]),
                                excerpt=" ".join(w["text"] for w in words[max(a-2,0):b+3])[:200]))
            if len(matches) == limit:
                return matches
            pos = text.find(needle,pos+len(needle))
    return matches
