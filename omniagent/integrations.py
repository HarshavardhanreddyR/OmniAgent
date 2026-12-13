"""Optional host adapters. Only the graph factory needs LangGraph installed."""
from contextlib import contextmanager
import json
import sqlite3
from typing import TypedDict


def _object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError('Repeated field')
        result[k] = v
    return result


def check_text(verifier, text):
    """Read the final JSON array. Ambiguous JSON is never forwarded."""
    try:
        if type(text) is not str or len(text) > 8 * 1024 * 1024:
            raise ValueError('Invalid input')
        records = json.loads(text, object_pairs_hook=_object)
        decision = verifier.verify(records)
        # Do not accept unencodable strings in a published result.
        if decision['allowed']:
            json.dumps(decision['output'], ensure_ascii=False).encode()
        return decision
    except (ValueError, TypeError, RecursionError, OverflowError):
        return dict(allowed=False, code='BAD_JSON', output=None, report_sha=None,
                    source_sha=None, audit=None)


def make_tool(verifier):
    """Return a normal Python callable accepted by create_deep_agent(tools=[...])."""
    def verify_report(records_json: str) -> str:
        """Check a draft JSON array against the frozen task. This does not deliver it."""
        result = check_text(verifier, records_json)
        return json.dumps({k: result[k] for k in ('allowed', 'code')})
    return verify_report


def record_once(db_path, job_id, verifier, text):
    """Record at most one accepted output per host job in a local SQLite file.

    Reopen the file on each call. This only deduplicates this local insert.
    It does not guarantee exactly-once delivery to an external service.
    """
    if type(job_id) is not str or not job_id.strip() or str(db_path) in ('', ':memory:'):
        raise ValueError('Use a durable file and a nonempty host job id')
    decision = check_text(verifier, text)
    if not decision['allowed']:
        return {'status': 'REVIEW', 'code': decision['code'], 'output': None}
    payload = json.dumps(decision['output'], sort_keys=True, ensure_ascii=False)
    values = (job_id, decision['source_sha'], payload)
    with _connect(db_path) as db:
        db.execute('CREATE TABLE IF NOT EXISTS accepted (job TEXT PRIMARY KEY, snapshot TEXT NOT NULL, payload TEXT NOT NULL)')
        inserted = db.execute('INSERT INTO accepted VALUES (?,?,?) ON CONFLICT(job) DO NOTHING', values)
        if inserted.rowcount == 1:
            return {'status': 'RECORDED', 'code': 'MATCH', 'output': decision['output']}
        prior = db.execute('SELECT snapshot,payload FROM accepted WHERE job=?', (job_id,)).fetchone()
        return {'status': 'REPLAY' if prior == values[1:] else 'JOB_CONFLICT',
                'code': 'ALREADY_RECORDED', 'output': None}


@contextmanager
def _connect(path):
    db = sqlite3.connect(path)
    try:
        with db:
            yield db
    finally:
        db.close()


class _Input(TypedDict):
    text: str


class _Output(TypedDict):
    status: str
    code: str
    output: list | None


class _State(TypedDict, total=False):
    text: str
    allowed: bool
    code: str
    status: str
    output: list | None


def make_gate(verifier, db_path, job_id):
    """Compile a LangGraph that consumes the final draft, not a prior tool verdict.

    Use invoke() and release only a RECORDED output. Never forward intermediate events.
    The caller owns the verifier, database path and logical job identifier.
    """
    from langgraph.graph import END, START, StateGraph

    def check(state):
        result = check_text(verifier, state['text'])
        return {'allowed': result['allowed'], 'code': result['code']}

    def record(state):
        return record_once(db_path, job_id, verifier, state['text'])

    g = StateGraph(_State, input_schema=_Input, output_schema=_Output)
    g.add_node('check', check)
    g.add_node('record', record)
    g.add_node('review', lambda s: {'status': 'REVIEW', 'output': None, 'code': s['code']})
    g.add_edge(START, 'check')
    g.add_conditional_edges('check', lambda s: 'record' if s['allowed'] else 'review')
    g.add_edge('record', END)
    g.add_edge('review', END)
    return g.compile()
