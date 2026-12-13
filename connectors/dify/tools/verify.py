from dify_plugin import Tool
from omniagent.bridge import Bridge, loads


class VerifyTool(Tool):
    def _invoke(self,tool_parameters):
        policy=loads(self.runtime.credentials['policy_json'])
        result=Bridge(policy).dispatch('verify_report',{'records':loads(tool_parameters['records_json'])})
        yield self.create_json_message(result)
