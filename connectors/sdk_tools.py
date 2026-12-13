"""Real SDK tool factories. Each wraps a host-owned final report policy."""
from omniagent.bridge import Bridge, dumps, loads


def gate_function(policy):
    bridge=Bridge(policy)
    def verify_report(records_json:str)->str:
        """Verify JSON report records against the immutable host policy."""
        return dumps(bridge.dispatch('verify_report',{'records':loads(records_json)}))
    return verify_report


def openai_tool(policy):
    from agents import function_tool
    return function_tool(gate_function(policy))


def crewai_tool(policy):
    from crewai.tools import tool
    return tool('verify_report')(gate_function(policy))


def autogen_tool(policy):
    from autogen_core.tools import FunctionTool
    return FunctionTool(gate_function(policy),description='Verify final report against host evidence')


def ag2_tool(policy):
    try:
        from ag2.tools import tool
    except ImportError:
        from autogen.tools import Tool
        return Tool(name='verify_report',description='Verify final report against host evidence',func_or_tool=gate_function(policy))
    return tool(gate_function(policy),name='verify_report',description='Verify final report against host evidence')


def llamaindex_tool(policy):
    from llama_index.core.tools import FunctionTool
    return FunctionTool.from_defaults(fn=gate_function(policy))


def langchain_tool(policy):
    from langchain_core.tools import StructuredTool
    return StructuredTool.from_function(gate_function(policy))
