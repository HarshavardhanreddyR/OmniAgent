"""Local versioned HTTP adapter; no remote deployment or UI coupling."""
import argparse
import json
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import uuid4

from .bridge import Bridge, VERSION, MAX_REQUEST, dumps, loads
from .bridge_schema import schemas

ROUTES={'/v1/verify/claim':'verify_claim','/v1/verify/report':'verify_report',
        '/v1/verify/table':'compare_tables','/v1/evidence/search':'find_evidence'}


def openapi():
    paths={}
    for path,tool in ROUTES.items():
        paths[path]={'post':dict(operationId=tool,summary=tool,
            requestBody={'required':True,'content':{'application/json':{'schema':schemas()[tool]}}},
            responses={'200':{'description':'Synchronous audit with job_id/report_id'},
                       '400':{'description':'Invalid request'},'413':{'description':'Body too large'}})}
    for path in ('/v1/jobs/{id}','/v1/reports/{id}'):
        paths[path]={'get':dict(operationId='get_'+('job' if 'jobs' in path else 'report'),
            parameters=[{'name':'id','in':'path','required':True,'schema':{'type':'string'}}],
            responses={'200':{'description':'Process-local completed job or audit'},'404':{'description':'Expired or unknown id'}})}
    return dict(openapi='3.1.0',info=dict(title='OmniAgent Evidence API',version=VERSION),
                servers=[{'url':'http://127.0.0.1:8787'}],paths=paths)


class Server(HTTPServer):
    def __init__(self,address,bridge):
        self.bridge=bridge;self.jobs=OrderedDict();self.job_bytes=0
        super().__init__(address,Handler)

    def store(self,result):
        raw=dumps(result).encode('utf-8')
        if len(raw)>32*1024*1024:raise ValueError('结果超过32MiB内存上限。')
        while self.jobs and (len(self.jobs)>=16 or self.job_bytes+len(raw)>32*1024*1024):
            _,old=self.jobs.popitem(last=False);self.job_bytes-=len(old)
        identity=uuid4().hex;self.jobs[identity]=raw;self.job_bytes+=len(raw)
        return identity


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup();self.connection.settimeout(10)

    def log_message(self,*args):pass

    def send_json(self,status,payload):
        raw=dumps(payload).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store')
        self.end_headers();self.wfile.write(raw)

    def do_GET(self):
        if self.path=='/openapi.json':return self.send_json(200,openapi())
        if self.path=='/health':return self.send_json(200,dict(app='OmniAgent Bridge',version=VERSION))
        for prefix in ('/v1/jobs/','/v1/reports/'):
            if self.path.startswith(prefix):
                identity=self.path[len(prefix):]
                raw=self.server.jobs.get(identity)
                if raw is None:return self.send_json(404,dict(error='NOT_FOUND'))
                if prefix=='/v1/jobs/':
                    return self.send_json(200,dict(id=identity,status='completed',report_id=identity))
                return self.send_json(200,json.loads(raw))
        self.send_json(404,dict(error='NOT_FOUND'))

    def do_POST(self):
        if self.path not in ROUTES:return self.send_json(404,dict(error='NOT_FOUND'))
        try:
            if self.headers.get('Transfer-Encoding'):raise ValueError('不支持分块上传。')
            length=self.headers.get('Content-Length','')
            if not length.isascii() or not length.isdecimal():raise ValueError('须提供Content-Length。')
            if len(length)>8 or int(length)>MAX_REQUEST:
                self.close_connection=True;return self.send_json(413,dict(error='REQUEST_TOO_LARGE'))
            if self.headers.get_content_type()!='application/json':raise ValueError('须使用application/json。')
            raw=self.rfile.read(int(length))
            if len(raw)!=int(length):raise ValueError('请求正文不完整。')
            result=self.server.bridge.dispatch(ROUTES[self.path],loads(raw))
            identity=self.server.store(result)
            self.send_json(200,dict(job_id=identity,report_id=identity,result=result))
        except (ValueError,TypeError,UnicodeError,RecursionError,ImportError) as exc:
            self.send_json(400,dict(error='INVALID_REQUEST',reason=str(exc)[:300]))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config');parser.add_argument('--port',type=int,default=8787)
    args=parser.parse_args(argv)
    policy=loads(Path(args.config).read_bytes()) if args.config else None
    with Server(('127.0.0.1',args.port),Bridge(policy)) as server:
        print(f'OmniAgent {VERSION} http://127.0.0.1:{server.server_port}',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass


if __name__=='__main__':main()
