import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from omniagent.contracts import InputError, loads
from tests.helpers import bundle


class R5Classification(unittest.TestCase):
    def test_extreme_unquoted_numbers_are_input_errors_with_paths(self):
        for token in ('1e100000000000000000000','1e-100000000000000000000'):
            with self.subTest(token=token), self.assertRaisesRegex(InputError, r'\$\.nested\[0\]\.rate'):
                loads('{"nested":[{"rate":'+token+'}]}')

    def test_cli_candidate_and_host_are_invalid_input(self):
        d,s=bundle()
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'sources').mkdir()
            (p/'task.json').write_text(json.dumps(d['task']))
            for candidate_side in (True,False):
                c=json.dumps(d); source=json.dumps(s['source'])
                if candidate_side:c=c.replace('"raw": "10"','"raw": 1e100000000000000000000')
                else:source=source.replace('"value": "10"','"value": 1e-100000000000000000000')
                (p/'candidate.json').write_text(c);(p/'sources/source.json').write_text(source)
                r=subprocess.run([sys.executable,'-m','omniagent','check',str(p/'candidate.json'),
                                  '--sources',str(p/'sources'),'--task',str(p/'task.json')],capture_output=True,text=True)
                result=json.loads(r.stdout)
                self.assertEqual((r.returncode,result['status'],result['claims']),(3,'INVALID_INPUT',[]))
                self.assertIn('.raw' if candidate_side else '.value',result['reason'])
