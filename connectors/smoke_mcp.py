"""Official MCP client -> actual stdio subprocess; no model/client UI needed."""
import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from omniagent.bridge import TOOLS


async def main():
    config=Path('connectors/host-policy.json').resolve()
    policy=json.loads(config.read_text(encoding='utf-8'))
    good=[dict(model='Model A',version='v1',accuracy='91',ref='1')]
    params=StdioServerParameters(command=sys.executable,args=['-B','-m','omniagent.bridge_mcp','--config',str(config)])
    async with stdio_client(params) as (reader,writer):
        async with ClientSession(reader,writer) as session:
            await session.initialize()
            listed=await session.list_tools()
            assert {tool.name for tool in listed.tools}==set(TOOLS)
            async def call(name,request):
                response=await session.call_tool(name,{'request':request})
                assert not response.isError,(name,response)
                return response.structuredContent or json.loads(response.content[0].text)
            verified=await call('verify_report',{'records':good});assert verified['allowed']
            bad=[dict(good[0],ref='2')]
            assert not (await call('verify_report',{'records':bad}))['allowed']
            preview=dict(source=policy['source'],record=good[0],keys=policy['keys'],value='accuracy')
            assert (await call('verify_claim',preview))['allowed']
            preview['record']={k:v for k,v in good[0].items() if k!='ref'}
            assert (await call('find_evidence',preview))['found']
            result=await call('compare_tables',dict(source=policy['source'],
                claims={'name':'claims.csv','text':'model,version,accuracy,ref\nModel A,v1,91,2\n'},
                keys=[[0,0],[1,1]],value=[2,2],citation=3))
            assert result['rows'][0]['code']=='CITATION_KEY_MISMATCH'
            assert (await call('explain_mismatch',{'audit':result}))['explanations']
            assert 'CITATION_KEY_MISMATCH' in (await call('export_audit_report',{'audit':result}))['content']
            denied=await session.call_tool('verify_report',{'request':{'records':good,'expected':[]}})
            assert denied.isError
            print(json.dumps(dict(transport='stdio',tools=sorted(TOOLS),good=True,bad=False,host_override='rejected')))


if __name__=='__main__':asyncio.run(main())
