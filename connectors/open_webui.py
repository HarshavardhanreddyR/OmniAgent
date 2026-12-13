"""title: OmniAgent Evidence
version: 0.6.0
description: Host-configured final report verification; no model calls.
"""
import os
from pathlib import Path
from omniagent.bridge import Bridge, loads, dumps


class Tools:
    def __init__(self):
        # Server operator configures this path; tool callers cannot change it.
        path=os.environ.get('OMNIAGENT_POLICY')
        self._bridge=Bridge(loads(Path(path).read_bytes())) if path else Bridge()

    async def verify_report(self,records_json:str)->str:
        """Check JSON records against server-owned source and expected scope."""
        return dumps(self._bridge.dispatch('verify_report',{'records':loads(records_json)}))
