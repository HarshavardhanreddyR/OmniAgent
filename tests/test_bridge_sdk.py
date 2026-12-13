"""Optional real-SDK smokes. Standard-library CI skips uninstalled packages."""
import asyncio
import importlib.util
import unittest
from connectors.sdk_demo import smoke


class SDKChecks(unittest.TestCase):
    def check_platform(self,platform):
        modules={'openai':'agents','crewai':'crewai','autogen':'autogen_core','ag2':'ag2',
                 'llamaindex':'llama_index','langchain':'langchain_core'}
        if importlib.util.find_spec(modules[platform]) is None:self.skipTest('Optional SDK not installed: '+platform)
        result=asyncio.run(smoke(platform))
        self.assertEqual(result['tool_outcomes'],[True,False])

    def test_openai(self):self.check_platform('openai')
    def test_crewai(self):self.check_platform('crewai')
    def test_autogen(self):self.check_platform('autogen')
    def test_ag2(self):self.check_platform('ag2')
    def test_llamaindex(self):self.check_platform('llamaindex')
    def test_langchain(self):self.check_platform('langchain')
