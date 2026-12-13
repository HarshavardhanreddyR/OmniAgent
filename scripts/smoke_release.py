"""Four required local-release demonstrations; no external dependencies."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from omniagent.contracts import loads
from omniagent.evaluate import check_untrusted
from omniagent.host import read_sources
from omniagent.runner import OfflineTools,parse_catalog,run


def read(path):
    return loads((ROOT/path).read_text(encoding='utf-8'))


source=read_sources(ROOT/'examples/real_conditions/sources')
task=read('examples/real_conditions/host-task.json')
for name,expected in [('correct','COMPLETE'),('misjoined','INCOMPLETE')]:
    result=check_untrusted(read('examples/real_conditions/'+name+'.json'),source,expected_task=task)
    assert result.status==expected,(name,result)
    print(name,result.status)
episode=read('examples/offline/episode.json')
initial=read_sources(ROOT/'examples/offline/sources')
outcomes=read('examples/offline/host-tools.json')
locked=read('examples/offline/host-task.json')
for policy,expected in [('F','COMPLETE'),('D','INCOMPLETE')]:
    result=run(episode['candidate'],initial,parse_catalog(episode['catalog']),OfflineTools(outcomes),policy=policy,expected_task=locked)
    assert result.decision.status==expected,(policy,result)
    print('supplement',policy,result.decision.status,'calls',result.calls,'cost',result.cost_units)
