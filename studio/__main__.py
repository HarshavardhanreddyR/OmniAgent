"""Local, single-operator workspace. Documents stay in process memory."""
import argparse
from hashlib import sha256
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from threading import RLock, Timer
from urllib.parse import parse_qs, unquote, urlsplit
import webbrowser

from . import scenarios
from omniagent import __version__, claims
from omniagent.intake import read_file
from .pdf import MAX_BYTES, locate, render
from .review import Workspace, ROOT

STATIC = Path(__file__).parent / 'static'
LOCK = RLock()
SESSIONS = OrderedDict()
IMAGES = OrderedDict()


def remember(work):
    SESSIONS[work.id]=work
    while len(SESSIONS)>4:
        SESSIONS.popitem(last=False)
    return work.info()


def picture(doc,p):
    key=(doc.digest,p)
    if key not in IMAGES:
        IMAGES[key]=render(doc.raw,p)
        if len(IMAGES)>14:
            IMAGES.popitem(last=False)
    return IMAGES[key]


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,data,kind='application/json',code=200,download=False):
        if not isinstance(data,bytes):
            data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        if download:
            self.send_header('Content-Disposition','attachment; filename="omniagent-evidence.json"')
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self):
        port=self.server.server_port
        host=self.headers.get('Host')
        if host not in (f'localhost:{port}',f'127.0.0.1:{port}') or self.headers.get('Origin') not in (None,'http://'+host):
            return self.send({'error':'仅允许本机工作台访问。'},code=403)
        url=urlsplit(self.path)
        path=url.path
        args={k:v[0] for k,v in parse_qs(url.query).items()}
        post=self.command=='POST'
        if not post and path in ('/workspace','/work.js','/shell.css','/shell.js','/home.js','/templates.json','/notebook.js','/work.css','/','/inspector','/inspect.css','/inspect.js','/traces.jsonl','/studio','/batch','/inspector.png','/home.css','/batch.css','/batch.js','/transfer.js','/paper','/tables.js','/tables.css','/capture.js','/app.js','/style.css','/mark.svg'):
            pages = {'/workspace':'work.html','/':'tables.html' if 'table' in args else 'home.html',
                     '/inspector':'inspect.html','/studio':'tables.html','/batch':'batch.html','/paper':'index.html'}
            item=STATIC/pages.get(path,path[1:])
            if path=='/inspector.png':
                return self.send(item.read_bytes(),'image/png')
            return self.send(item.read_bytes(),{'.json':'application/json','.jsonl':'application/x-ndjson','.html':'text/html','.css':'text/css','.js':'text/javascript','.svg':'image/svg+xml'}[item.suffix]+'; charset=utf-8')
        if not post and path=='/api/catalog':
            return self.send(list(scenarios.CASES.values()))
        if path=='/api/ready':
            return self.send(dict(ok=True,demo=(self.server.data/'kutorglo.pdf').is_file(),version=__version__,
                                  app='OmniAgent Studio', instance=sha256(str(ROOT.resolve()).encode()).hexdigest()[:16]))
        if post and self.headers.get('X-Workspace')!='local':
            return self.send({'error':'请从工作台操作。'},code=403)
        size=int(self.headers.get('Content-Length',0))
        if not 0<=size<=MAX_BYTES:
            raise ValueError('文件超过 32 MB。')
        raw=self.rfile.read(size) if post else b''
        name=unquote(self.headers.get('X-Pdf-Name','document.pdf'))[:160]
        if post and path=='/api/intake':
            return self.send(read_file(raw, name))
        if post and path in ('/api/extract','/api/review','/api/suggest'):
            data = json.loads(raw)
            src = data['source']
            if path=='/api/suggest':
                return self.send(claims.suggest(src))
            if path=='/api/review':
                return self.send(claims.review(src, data['rule'], data['candidates']))
            if data.get('engine') in ('ollama','vllm'):
                return self.send(claims.local_candidates(src, data['text'], data['rule'],data['engine'],data['model']))
            return self.send(claims.extract_claims(src, data['text'], data.get('rule')))
        if post and path.startswith('/api/table/'):
            return self.send(scenarios.handle(path[11:],args,raw,name,SESSIONS))
        if post and path=='/api/demo':
            source=self.server.data/'kutorglo.pdf'
            if not source.exists():
                raise ValueError('缺少示例 PDF，请先运行 python -m studio.samples 或自行导入。')
            work=Workspace(source.read_bytes(),'Kutorglo et al. · RSC Advances, 2023',demo=True)
            si=self.server.data/'kutorglo-si.pdf'
            if si.is_file() and sha256(si.read_bytes()).hexdigest()=='51551e31da28383000b5c7ea4661da09e38b4ec912a9fe8c2094f0bd4f2574c7':
                work.add_si(si.read_bytes(),'Supporting Information · Kutorglo et al.')
            return self.send(remember(work))
        if post and path=='/api/upload':
            return self.send(remember(Workspace(raw,name)))
        if path not in {'/api/si','/api/page','/api/export','/api/search','/api/snippet','/api/confirm','/api/check','/api/restore'}:
            return self.send({'error':'没有这个页面，请从工作台重新进入。'},code=404)
        work=SESSIONS.get(args.get('id'))
        if not work:
            return self.send({'error':'请先导入论文，或重新打开示例。'},code=404)
        SESSIONS.move_to_end(work.id)
        if post and path=='/api/si':
            work.add_si(raw,name)
            return self.send(work.info())
        if not post and path=='/api/page':
            idx=int(args['doc'])
            if not 0<=idx<len(work.docs):
                raise ValueError('文档不存在。')
            return self.send(picture(work.docs[idx],int(args['p'])),'image/png')
        if not post and path=='/api/export':
            return self.send(dict(schema='oa-review-1',**work.info(),history=work.history),download=True)
        if not post:
            return self.send({'error':'无此页面。'},code=404)
        data=json.loads(raw)
        if path=='/api/search':
            return self.send([dict(doc=i,**hit) for i,d in enumerate(work.docs)
                              for hit in locate(d.pages,data['query'][:140])])
        if path=='/api/snippet':
            return self.send(dict(text=work.snippet(data)))
        if path=='/api/confirm':
            record=work.confirm(data)
            return self.send(dict(selected=record['id'],workspace=work.info()))
        if path=='/api/check':
            if set(data)-{'rid','mode','budget','other','rate','donor'}:
                raise ValueError('不能通过候选修改任务或证据。')
            return self.send(work.evaluate(**data))
        if path=='/api/restore':
            if data.get('schema')!='oa-review-1' or [d['sha'] for d in data['docs']]!=[d.digest for d in work.docs]:
                raise ValueError('PDF 摘要或材料顺序不一致。请先导入导出时的同一组文档。')
            # Re-read all anchors. Never import a trusted flag or a historical decision as current truth.
            restored=[]
            for record in data['rows'][:100]:
                if record.get('origin')!='manual':
                    continue
                for anchor in record['anchors'].values():
                    work.snippet(anchor)
                restored.append(dict(**{k:record.get(k) for k in ('sample','experiment','rate','light','unit','donor_added','anchors')},
                                     id='draft-'+str(len(work.rows)+len(restored)),origin='draft',confirmed=False,
                                     notes=['导入记录，请重新核对后确认。']))
            history=data.get('history',[])[-30:]
            for packet in history:
                if packet['mode'] not in ('same','mixed','gap') or not isinstance(packet['decision']['status'],str):
                    raise ValueError('未知的记录格式。')
                if any(type(packet[k]) not in (int,float) for k in ('calls','budget','cost','elapsed')):
                    raise ValueError('记录中的预算格式无效。')
                for anchor in [*packet['initial'].values(),*packet['opened']]:
                    self_text=work.snippet(anchor)
                    if not self_text or anchor['source_revision']!=work.docs[anchor['doc']].digest:
                        raise ValueError('来源版本与历史引用不匹配。')
                for event in packet['events']:
                    if event['event']=='initial':
                        if any(ev['field'] not in ('light','rate','donor_added') for ev in event['candidate']['evidence']):
                            raise ValueError('历史字段无效。')
                    elif event['event']=='observation':
                        str(event['decision']['status'])
                    elif event['event']=='reserve':
                        if type(event['action']['upper_cost'])!=int or type(event['remaining_calls'])!=int:
                            raise ValueError('历史调用格式无效。')
                    elif event['event']=='tool_result':
                        str(event['status'])
            if len(work.rows)+len(restored)>500:
                raise ValueError('当前记录较多，请重新导入原文后恢复。')
            work.rows.extend(restored)
            return self.send(dict(workspace=work.info(),count=len(restored),history=history))
        self.send({'error':'无此操作。'},code=404)

    def do_GET(self):
        try:
            with LOCK:
                self.dispatch()
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            pass
        except (KeyError,ValueError,IndexError,TypeError,AttributeError) as exc:
            self.send({'error':str(exc)[:240]},code=400)
        except Exception as exc:
            self.send({'error':'处理失败，请检查 PDF 或重新导入。'+type(exc).__name__},code=500)

    do_POST=do_GET


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--data',type=Path,default=ROOT/'demo-data')
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    server.data=args.data.resolve()
    url=f'http://127.0.0.1:{server.server_port}/'
    print(f'OmniAgent  {url}  (Ctrl+C to stop)',flush=True)
    if args.open:
        Timer(.4,webbrowser.open,args=[url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__=='__main__':
    main()
