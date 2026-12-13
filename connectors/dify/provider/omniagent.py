from dify_plugin import ToolProvider
from omniagent.bridge import Bridge, loads


class OmniAgentProvider(ToolProvider):
    def _validate_credentials(self,credentials):
        Bridge(loads(credentials['policy_json']))
