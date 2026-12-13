"""python -m omniagent check candidate.json --sources HOST_DIRECTORY"""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from .contracts import Decision, InputError, loads
from .evaluate import check
from .host import read_sources

EXIT_CODES = {'COMPLETE': 0, 'INCOMPLETE': 1, 'REVIEW': 2, 'INVALID_INPUT': 3,
              'ERROR': 4, 'OUTPUT_MISMATCH': 5}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Offline single-group evidence check')
    parser.add_argument('command', choices=['check','run'])
    parser.add_argument('candidate')
    parser.add_argument('--sources', required=True, help='host-selected trusted structured source directory')
    parser.add_argument('--task', help='independent host-frozen task JSON; required when candidate is untrusted')
    parser.add_argument('--tools', help='host-owned offline tool outcomes JSON for run')
    parser.add_argument('--policy', choices=['D','F','J','M','V','All'], default='F')
    parser.add_argument('--trace', help='new JSONL trace path; existing files are rejected')
    args = parser.parse_args(argv)
    try:
        data = loads(Path(args.candidate).read_text(encoding='utf-8-sig'))
        expected = loads(Path(args.task).read_text(encoding='utf-8-sig')) if args.task else None
        if args.command=='check':
            decision = check(data, read_sources(args.sources), expected_task=expected)
            output=asdict(decision)
        else:
            from .contracts import obj
            from .runner import OfflineTools, parse_catalog, run
            obj(data,('candidate','catalog'),'$.episode')
            if not args.tools:
                raise InputError('$.tools: run requires independently selected host tool outcomes')
            outcomes=loads(Path(args.tools).read_text(encoding='utf-8-sig'))
            result=run(data['candidate'],read_sources(args.sources),parse_catalog(data['catalog']),
                       OfflineTools(outcomes),policy=args.policy,trace_path=args.trace,expected_task=expected)
            decision=result.decision
            output=dict(decision=asdict(decision),calls=result.calls,cost_units=result.cost_units,
                        elapsed_ms=result.elapsed_ms,trace=args.trace)
    except InputError as exc:
        decision = Decision('INVALID_INPUT', str(exc))
        output=asdict(decision)
    except (OSError, UnicodeError) as exc:
        decision = Decision('ERROR', f'{type(exc).__name__}: {exc}')
        output=asdict(decision)
    except Exception as exc:
        decision = Decision('ERROR', f'unexpected {type(exc).__name__}: {exc}')
        output=asdict(decision)
    print(json.dumps(output, ensure_ascii=False, allow_nan=False))
    return EXIT_CODES.get(decision.status,6)


if __name__ == '__main__':
    sys.exit(main())
