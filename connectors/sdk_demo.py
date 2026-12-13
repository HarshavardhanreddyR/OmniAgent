"""python -m connectors.sdk_demo PLATFORM; executes tools locally, no LLM."""
import argparse
import asyncio
import json
import inspect

from omniagent.bridge import Bridge
from connectors import sdk_tools

POLICY=dict(source=dict(name='results.csv',text='id,version,value\nA,v1,91\nA,v2,91\n'),
            keys=['id','version'],value='value',unit=None,expected=[dict(id='A',version='v1')])
GOOD=[dict(id='A',version='v1',value='91',ref='1')]
BAD=[dict(id='A',version='v1',value='91',ref='2')]


async def smoke(platform):
    function=getattr(sdk_tools,platform+'_tool')(POLICY)
    outcomes=[]
    for records in (GOOD,BAD):
        args={'records_json':json.dumps(records)}
        if platform=='openai':
            from agents.tool_context import ToolContext
            context=ToolContext(context=None,tool_name=function.name,tool_call_id='offline-smoke',tool_arguments=json.dumps(args))
            result=await function.on_invoke_tool(context,json.dumps(args))
        elif platform=='crewai':result=function.run(**args)
        elif platform=='autogen':
            from autogen_core import CancellationToken
            result=await function.run_json(args,CancellationToken())
        elif platform=='ag2':
            if function.__class__.__module__.startswith('ag2.'):
                from ag2.events import ToolCallEvent
                from ag2.context import ConversationContext
                event=ToolCallEvent(name=function.name,arguments=json.dumps(args))
                response=await function(event,ConversationContext(stream=None))
                result=response.result.parts[0].content
            else:
                result=function(**args)
                if inspect.isawaitable(result):result=await result
        elif platform=='llamaindex':result=function.call(**args).raw_output
        else:result=function.invoke(args)
        if not isinstance(result,dict):result=json.loads(result)
        outcomes.append(result['allowed'])
    assert outcomes==[True,False],outcomes
    # Host must reverify final records; a prior successful tool result cannot
    # authorize a changed final answer.
    final=Bridge(POLICY).dispatch('verify_report',{'records':BAD})
    assert not final['allowed']
    return dict(platform=platform,tool_outcomes=outcomes,changed_final=final['code'])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('platform',choices=['openai','crewai','autogen','ag2','llamaindex','langchain'])
    print(json.dumps(asyncio.run(smoke(parser.parse_args().platform))))


if __name__=='__main__':main()
