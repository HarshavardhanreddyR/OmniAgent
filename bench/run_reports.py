"""Run the frozen structured-report controls. Optional framework execution is local."""
import argparse
import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sqlite3
from importlib.metadata import version

from omniagent import EvidenceVerifier, Table
from omniagent.integrations import make_gate, make_tool, record_once
from .report_baseline import strict_join

FROZEN = 'bd93cd5668485dd4f795bd8946b732f003e432137d45c344e13011616a1144d4'


def fixture(c):
    b = io.StringIO(newline='')
    w = csv.writer(b)
    w.writerows([c['header'], *c['source']])
    table = Table(b.getvalue().encode(), c['family']+'.csv')
    return EvidenceVerifier(table, keys=c['keys'], value=c['value'], unit=c['unit'], expected=c['expected'])


def generate(tool, draft, final):
    """Script the chat responses, but execute the installed Deep Agents tool loop."""
    from deepagents import create_deep_agent
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage, ToolMessage

    class Script(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    responses = []
    if draft is not None:
        call = dict(id='draft-check', name='verify_report', args={'records_json': json.dumps(draft)})
        responses.append(AIMessage(content='', tool_calls=[call]))
    responses.append(AIMessage(content=json.dumps(final)))
    model = Script(responses=responses)
    app = create_deep_agent(model=model, tools=[tool])
    messages = app.invoke({'messages': [{'role':'user','content':'Prepare the two requested rows.'}]})['messages']
    tools = [m for m in messages if isinstance(m, ToolMessage)]
    assert len(tools) == int(draft is not None)
    return messages[-1].content, json.loads(tools[0].content) if tools else None


def run(c, db, framework):
    verifier = fixture(c)
    tool = make_tool(verifier)
    if framework:
        text, prior = generate(tool, c['draft'], c['final'])
        def gate():
            return make_gate(verifier, db, c['id']).invoke({'text': text})
    else:
        text = json.dumps(c['final'])
        prior = json.loads(tool(json.dumps(c['draft']))) if c['draft'] is not None else None
        def gate():
            return record_once(db, c['id'], verifier, text)
    assert json.loads(text) == c['final']
    source = [dict(zip(c['header'], r)) for r in c['source']]
    baseline = strict_join(source, c['keys'], c['value'], c['unit'], c['expected'], c['final'])
    direct = verifier.verify(c['final'])
    delivered = gate()
    retry = None
    if c['retry']:
        # Model lost acknowledgement: forget the first result and reconstruct the graph.
        retry = gate()
        assert retry['status'] == 'REPLAY' and retry['output'] is None
    accepted = delivered['status'] == 'RECORDED'
    assert accepted == direct['allowed'] == baseline == c['valid'], (c['id'], delivered, direct['code'])
    assert delivered['output'] == (c['final'] if accepted else None)
    if direct['audit']:
        for pool in direct['audit']['evidence'].values():
            for cell in pool:
                assert cell['sha'] == direct['source_sha']
                assert c['source'][cell['row']][cell['col']] == cell['raw']
    return dict(id=c['id'], family=c['family'], expected=c['valid'], direct=direct['allowed'],
                join=baseline, prior=prior, final=delivered, retry=retry, source_sha=direct['source_sha'],
                report_sha=direct['report_sha'], draft=c['draft'], submitted=c['final'],
                source=source, keys=c['keys'],
                issues=[{'index':r['index'],'code':r['code'],'reason':r['reason'],
                         'evidence_rows':r['evidence_rows']} for r in direct['audit']['rows']
                        if r['status']!='COMPLETE'] if direct['audit'] else [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--cases', type=Path, required=True)
    ap.add_argument('--framework', action='store_true')
    args = ap.parse_args()
    for flag in ('LANGSMITH_TRACING','LANGCHAIN_TRACING_V2','LANGCHAIN_TRACING'):
        os.environ[flag] = 'false'
    raw = args.cases.read_bytes()
    if sha256(raw).hexdigest() != FROZEN or not __debug__:
        raise ValueError('Use the frozen fixture generator and normal Python assertions.')
    cases = json.loads(raw)
    args.out.mkdir(parents=True, exist_ok=False)
    db = args.out/'outbox.sqlite'
    rows = []
    with (args.out/'outcomes.jsonl').open('w', encoding='utf8') as f:
        for c in cases:
            item = run(c, db, args.framework)
            print(json.dumps(item), file=f, flush=True)
            rows.append(item)
    with sqlite3.connect(db) as con:
        ids = {v[0] for v in con.execute('SELECT job FROM accepted')}
    assert ids == {c['id'] for c in cases if c['valid']}
    def stats(choices):
        return dict(allowed=sum(choices),
                    incorrect_allow=sum(x and not r['expected'] for x,r in zip(choices,rows)),
                    incorrect_deny=sum(not x and r['expected'] for x,r in zip(choices,rows)))
    summary = dict(mode='framework' if args.framework else 'direct', cases=len(rows), sha256=FROZEN,
                   versions={p: version(p) for p in ('deepagents','langgraph','langchain')} if args.framework else {},
                   recorded=len(ids), retries=sum(bool(r['retry']) for r in rows),
                   calls=sum(r['prior'] is not None for r in rows),
                   raw=stats([True]*len(rows)),
                   last_tool_or_deny=stats([bool(r['prior'] and r['prior']['allowed']) for r in rows]),
                   join=stats([r['join'] for r in rows]), sdk=stats([r['direct'] for r in rows]),
                   host=stats([r['final']['status']=='RECORDED' for r in rows]))
    (args.out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
