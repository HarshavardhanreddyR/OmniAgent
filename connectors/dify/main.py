from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'vendor'))
from dify_plugin import Plugin, DifyPluginEnv

if __name__=='__main__':Plugin(DifyPluginEnv(MAX_REQUEST_TIMEOUT=120)).run()
