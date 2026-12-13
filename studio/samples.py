"""Fetch open-access example documents once. No user documents are sent."""
from pathlib import Path
from urllib.request import urlopen
from hashlib import sha256
from .review import ROOT, DEMO_SHA

BASE='https://pmc-oa-opendata.s3.amazonaws.com/PMC10414019.1/'
FILES = [
    ('kutorglo.pdf', 'PMC10414019.1.pdf', DEMO_SHA),
    ('kutorglo-si.pdf', 'RA-013-D3RA04049F-s001.pdf','51551e31da28383000b5c7ea4661da09e38b4ec912a9fe8c2094f0bd4f2574c7')
]


def main():
    folder=ROOT/'demo-data'
    folder.mkdir(exist_ok=True)
    for name,remote,expected in FILES:
        path=folder/name
        if path.exists():
            raw=path.read_bytes()
        else:
            with urlopen(BASE+remote,timeout=45) as response:
                raw=response.read(32*1024*1024)
        if sha256(raw).hexdigest()!=expected:
            raise ValueError(f"Unexpected PDF checksum: {name}. Existing files were not replaced.")
        if not path.exists():
            path.write_bytes(raw)
        print('Verified',name)


if __name__=='__main__':
    main()
