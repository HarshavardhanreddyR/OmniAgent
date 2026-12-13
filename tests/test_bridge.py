import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from omniagent.bridge import Bridge, TOOLS, loads, read_tables
from omniagent.bridge_cli import main
from omniagent.bridge_rest import Server, openapi
from connectors.sdk_demo import POLICY, GOOD, BAD


def compare():
    return dict(source={'name':'s.csv','text':'id,version,value\nA,v1,91\nA,v2,91\n'},
                claims={'name':'README.md','text':'# Results\n\n| id | version | value | ref |\n| --- | --- | --- | --- |\n| A | v1 | 91 | R2 |\n'},
                keys=[[0,0],[1,1]],value=[2,2],citation=3)


class BridgeChecks(unittest.TestCase):
    def test_six_tools_and_frozen_report_policy(self):
        bridge=Bridge(POLICY)
        self.assertEqual(len(TOOLS),6)
        self.assertTrue(bridge.dispatch('verify_report',{'records':GOOD})['allowed'])
        self.assertFalse(bridge.dispatch('verify_report',{'records':BAD})['allowed'])
        with self.assertRaises(ValueError):Bridge().dispatch('verify_report',{'records':GOOD})
        with self.assertRaises(ValueError):bridge.dispatch('verify_report',{'records':GOOD,'expected':[]})

    def test_compare_physical_markdown_line_and_valid_suggestion(self):
        result=Bridge().dispatch('compare_tables',compare())
        row=result['rows'][0]
        self.assertEqual((row['code'],row['line'],row['source_line'],row['suggestion_line']),
                         ('CITATION_KEY_MISMATCH',5,3,2))
        self.assertFalse(result['allowed'])

    def test_single_claim_preview_and_search_do_not_override_host_gate(self):
        request=dict(source=POLICY['source'],record=GOOD[0],keys=['id','version'],value='value')
        self.assertTrue(Bridge().dispatch('verify_claim',request)['allowed'])
        request['record']={k:v for k,v in GOOD[0].items() if k!='ref'}
        result=Bridge().dispatch('find_evidence',request)
        self.assertTrue(result['found']);self.assertEqual(result['suggestion'],0)
        request['record']['value']='92'
        self.assertFalse(Bridge().dispatch('find_evidence',request)['found'])

    def test_explain_and_three_export_formats_offline(self):
        bridge=Bridge();result=bridge.dispatch('compare_tables',compare())
        explanation=bridge.dispatch('explain_mismatch',{'audit':result})
        self.assertEqual(explanation['explanations'][0]['code'],'CITATION_KEY_MISMATCH')
        for format in ('json','markdown','csv'):
            exported=bridge.dispatch('export_audit_report',{'audit':result,'format':format})
            self.assertIn('CITATION_KEY_MISMATCH',exported['content'])

    def test_markdown_multiple_tables_escaped_pipes_fences_and_bad_rows(self):
        raw=b'```\n| a | b |\n| --- | --- |\n| X | Y |\n```\n\n| id | value |\n| --- | --- |\n| A | one\\|two |\n'
        parsed=read_tables(raw,'README.md')
        self.assertEqual(len(parsed),1)
        self.assertEqual(parsed[0]['table'].info()['rows'],[['A','one|two']])
        self.assertEqual(parsed[0]['lines'],[9])
        with self.assertRaises(ValueError):read_tables(b'| a | b |\n| --- | --- |\n| x |\n','a.md')

    def test_multiline_csv_records_keep_physical_line_numbers(self):
        parsed=read_tables(b'id,value\nA,"line1\nline2"\nB,text\n','s.csv')[0]
        self.assertEqual(parsed['lines'],[2,4])

    def test_cli_readme_real_exit_code_line_and_suggestion(self):
        command=[sys.executable,'-B','-m','omniagent.bridge_cli','check','--source','connectors/results.csv',
                 '--claims','connectors/README.md','--keys','model:model,version:version',
                 '--value','accuracy:accuracy','--citation','ref','--format','github']
        run=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(run.returncode,1,run.stderr)
        self.assertIn('line=7,title=CITATION_KEY_MISMATCH',run.stdout)
        self.assertIn('建议原表行(1基)=1',run.stdout)

    def test_duplicate_json_and_unknown_tool_or_fields_reject(self):
        with self.assertRaises(ValueError):loads(b'{"x":1,"x":2}')
        with self.assertRaises(ValueError):loads(b'{"x":NaN}')
        with self.assertRaises(ValueError):Bridge().dispatch('bad',{})
        with self.assertRaises(ValueError):Bridge().dispatch('compare_tables',dict(compare(),path='file'))

    def test_robot_payloads_are_offline_content(self):
        from connectors.bots import payload
        report=Bridge().dispatch('compare_tables',compare())
        for platform in ('feishu','wecom','dingtalk'):
            self.assertIn('CITATION_KEY_MISMATCH',json.dumps(payload(platform,report)))
        long={'rows':[{'reason':'中文'*5000,'code':'VALUE_MISMATCH'}]}
        wecom=payload('wecom',long)
        self.assertLessEqual(len(wecom['text']['content'].encode('utf-8')),1800)

    def test_openapi_static_snapshots_match_runtime(self):
        live=openapi()
        self.assertEqual(json.loads(Path('connectors/openapi.json').read_text(encoding='utf-8')),live)
        legacy=json.loads(Path('connectors/openapi-3.0.json').read_text(encoding='utf-8'))
        self.assertEqual(legacy['openapi'],'3.0.3')
        self.assertEqual(set(legacy['paths']),set(live['paths']))


class RestChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=Server(('127.0.0.1',0),Bridge(POLICY))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.base='http://127.0.0.1:'+str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()

    def request(self,path,body=None):
        req=Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,
                    headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=5) as response:return json.load(response)

    def test_all_six_routes_and_openapi_real_http(self):
        requests={'/v1/verify/report':{'records':GOOD},'/v1/verify/table':compare(),
                  '/v1/verify/claim':dict(source=POLICY['source'],record=GOOD[0],keys=POLICY['keys'],value='value'),
                  '/v1/evidence/search':dict(source=POLICY['source'],record={k:v for k,v in GOOD[0].items() if k!='ref'},keys=POLICY['keys'],value='value')}
        for route,body in requests.items():
            post=self.request(route,body);identity=post['job_id']
            self.assertEqual(self.request('/v1/jobs/'+identity)['status'],'completed')
            self.assertEqual(self.request('/v1/reports/'+identity),post['result'])
        spec=self.request('/openapi.json')
        self.assertEqual(len(spec['paths']),6)
        self.assertEqual(spec['info']['version'],'0.6.0')

    def test_rest_does_not_allow_candidate_host_reconfiguration(self):
        with self.assertRaises(HTTPError) as raised:
            self.request('/v1/verify/report',{'records':GOOD,'expected':[]})
        self.assertEqual(raised.exception.code,400)
        with self.assertRaises(HTTPError) as raised:self.request('/v1/jobs/unknown')
        self.assertEqual(raised.exception.code,404)

    def test_job_store_bounded_eviction(self):
        old=self.server.store({'test':0})
        for i in range(17):self.server.store({'test':i})
        self.assertLessEqual(len(self.server.jobs),16)
        self.assertNotIn(old,self.server.jobs)

    def test_large_stored_report_is_not_subject_to_request_parser_limit(self):
        identity=self.server.store({'content':'x'*(8*1024*1024+1)})
        self.assertEqual(len(self.request('/v1/reports/'+identity)['content']),8*1024*1024+1)

    def test_openapi_schema_if_optional_validator_installed(self):
        try:from openapi_spec_validator import validate
        except ImportError:self.skipTest('Optional OpenAPI validator not installed')
        validate(openapi())
