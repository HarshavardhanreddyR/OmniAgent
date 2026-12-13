"""Run this standalone script after installing omniagent-evidence from this repo."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from omniagent import EvidenceVerifier, Table
from omniagent.integrations import make_tool, record_once


def main():
    source = Table(b"api,build,p95,unit\ncart,v1,80,ms\ncart,v2,80,ms\npay,v1,95,ms\n", "metrics.csv")
    verify = EvidenceVerifier(source, keys=["api", "build"], value="p95", unit="unit",
                              expected=[{"api":"cart", "build":"v1"}, {"api":"pay", "build":"v1"}])
    good = [dict(api="cart", build="v1", p95="80", unit="ms", ref="R1"),
            dict(api="pay", build="v1", p95="95", unit="ms", ref="R3")]
    changed = [dict(good[0], ref="R2"), good[1]]
    print("Draft", make_tool(verify)(json.dumps(good)))
    with TemporaryDirectory() as directory:
        db = Path(directory)/"reports.sqlite"
        for case, records in [("changed",changed), ("missing",good[:1]), ("correct",good), ("retry",good)]:
            result = record_once(db, "nightly-001", verify, json.dumps(records))
            print(case, result["status"], result["code"])


if __name__ == "__main__":
    main()
