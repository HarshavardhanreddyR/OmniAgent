"""Reusable stdlib client for Dify/FastGPT/Coze/native workflow hosts."""
import json
from urllib.request import Request, urlopen


def verify(records,base='http://127.0.0.1:8787'):
    request=Request(base.rstrip('/')+'/v1/verify/report',
                    data=json.dumps({'records':records}).encode('utf-8'),
                    headers={'Content-Type':'application/json'})
    with urlopen(request,timeout=30) as response:result=json.load(response)['result']
    if result.get('allowed') is not True:raise ValueError('Evidence review required: '+result['code'])
    return result['output']
