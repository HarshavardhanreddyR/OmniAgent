"""Benchmark table checks with Markdown/CSV physical line diagnostics."""
import argparse
from pathlib import Path
import sys

from .bridge import Bridge, dumps, export, loads, locate, read_tables
from .batch import audit


def _mapping(raw):
    left,sep,right=raw.partition(':')
    if not sep or not left or not right:raise ValueError('映射须为原表字段:报告字段。')
    return left,right


def annotations(result):
    def esc(text):return str(text).replace('%','%25').replace('\r','%0D').replace('\n','%0A')
    lines=[]
    for row in result['rows']:
        if row['status']=='COMPLETE':continue
        path=esc(row['file']).replace(':','%3A').replace(',','%2C')
        message=row['reason']+' 建议原表行(1基)='+str(row['suggestion']+1 if row['suggestion'] is not None else '无')
        lines.append(f"::error file={path},line={row['line']},title={row['code']}::{esc(message)}")
    lines.append(f"OmniAgent: {sum(r['status']=='COMPLETE' for r in result['rows'])}/{len(result['rows'])} verified")
    return '\n'.join(lines)


def main(argv=None):
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__);subs=parser.add_subparsers(dest='command',required=True)
    check=subs.add_parser('check');check.add_argument('--source',required=True);check.add_argument('--claims',required=True)
    check.add_argument('--keys',required=True);check.add_argument('--value',required=True);check.add_argument('--unit')
    check.add_argument('--citation');check.add_argument('--source-table',type=int,default=0);check.add_argument('--claims-table',type=int,default=0)
    check.add_argument('--format',choices=['json','markdown','github'],default='json')
    call=subs.add_parser('call');call.add_argument('tool');call.add_argument('--request',required=True);call.add_argument('--config')
    args=parser.parse_args(argv)
    try:
        if args.command=='call':
            policy=loads(Path(args.config).read_bytes()) if args.config else None
            result=Bridge(policy).dispatch(args.tool,loads(Path(args.request).read_bytes()))
            print(dumps(result));return 0 if result.get('allowed',True) else 1
        if args.source_table<0 or args.claims_table<0:raise ValueError('表索引必须非负。')
        source=read_tables(Path(args.source).read_bytes(),args.source)[args.source_table]
        claims=read_tables(Path(args.claims).read_bytes(),args.claims)[args.claims_table]
        sh=source['table'].info()['columns'];ch=claims['table'].info()['columns']
        def pair(raw):
            left,right=_mapping(raw);return [sh.index(left),ch.index(right)]
        result=audit(source['table'],claims['table'],keys=[pair(p) for p in args.keys.split(',')],
                     value=pair(args.value),unit=pair(args.unit) if args.unit else None,
                     citation=ch.index(args.citation) if args.citation else None)
        locate(result,source,claims)
        print(annotations(result) if args.format=='github' else
              export(result,'markdown')['content'] if args.format=='markdown' else dumps(result))
        return 0 if result['allowed'] else 1
    except (ValueError,TypeError,UnicodeError,IndexError,OSError,ImportError,RecursionError) as exc:
        print('OmniAgent配置/输入错误: '+str(exc)[:300],file=sys.stderr);return 2


if __name__=='__main__':raise SystemExit(main())
