"""Official MCP SDK stdio adapter; optional dependency: mcp>=1.26,<2."""
import argparse
import asyncio
from pathlib import Path

from .bridge import Bridge, TOOLS, VERSION, loads, dumps
from .bridge_schema import schemas


def create_server(bridge):
    from mcp.server.lowlevel import Server
    from mcp import types
    server=Server('omniagent_evidence',version=VERSION)
    descriptions={
        'verify_claim':'Preview one claim: request={source:{name,text},record,keys:[field],value:field,unit?:field,citation?:field}. Not a final host gate.',
        'verify_report':'Verify final records against startup host policy; request={records:[object]}. Cannot change source, scope or schema.',
        'find_evidence':'Find support for exact keys/value/unit: request={source:{name,text},record(without ref),keys,value,unit?}. No fuzzy search.',
        'compare_tables':'Audit two tables: request={source:{name,text},claims:{name,text},keys:[[sourceCol,claimCol]],value:[sourceCol,claimCol],unit?,citation?,overrides?}. Zero based.',
        'explain_mismatch':'Explain supplied audit rows; request={audit:object}. This does not independently verify evidence.',
        'export_audit_report':'Generate offline report content only; request={audit:object,format?:json|csv|markdown}. No files or messages sent.',
    }
    @server.list_tools()
    async def list_tools():
        return [types.Tool(name=name,description=descriptions[name],
                inputSchema={'type':'object','properties':{'request':schemas()[name]},
                             'required':['request'],'additionalProperties':False},
                annotations=types.ToolAnnotations(readOnlyHint=True,destructiveHint=False,
                                                 idempotentHint=True,openWorldHint=False)) for name in TOOLS]
    @server.call_tool()
    async def call_tool(name,arguments):
        try:
            if type(arguments) is not dict or set(arguments)!={'request'}:raise ValueError('必须且只能提供request。')
            result=bridge.dispatch(name,arguments['request'])
            return types.CallToolResult(content=[types.TextContent(type='text',text=dumps(result))],structuredContent=result)
        except (ValueError,TypeError,UnicodeError,ImportError,RecursionError) as exc:
            return types.CallToolResult(isError=True,content=[types.TextContent(type='text',text=str(exc)[:300])])
    return server


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config')
    args=parser.parse_args(argv)
    policy=loads(Path(args.config).read_bytes()) if args.config else None
    async def run():
        from mcp.server.stdio import stdio_server
        server=create_server(Bridge(policy))
        async with stdio_server() as (reader,writer):
            await server.run(reader,writer,server.create_initialization_options())
    asyncio.run(run())


if __name__=='__main__':main()
