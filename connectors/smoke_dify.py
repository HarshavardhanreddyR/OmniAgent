"""Invoke the actual Dify Tool runtime locally, without a daemon or model."""
import json
from dify_plugin.entities.tool import ToolRuntime
from connectors.dify.tools.verify import VerifyTool
from connectors.dify.provider.omniagent import OmniAgentProvider
from connectors.sdk_demo import POLICY,GOOD,BAD


def main():
    runtime=ToolRuntime(credentials={'policy_json':json.dumps(POLICY)},user_id=None,session_id=None)
    tool=VerifyTool(runtime=runtime,session=None)
    outcomes=[]
    for records in (GOOD,BAD):
        messages=list(tool.invoke({'records_json':json.dumps(records)}))
        result=messages[0].message.json_object
        outcomes.append(result['allowed'])
    assert outcomes==[True,False],outcomes
    print(json.dumps(dict(platform='dify-plugin',outcomes=outcomes,daemon='not exercised')))


if __name__=='__main__':main()
