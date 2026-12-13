"""Build a local self-contained plugin directory; no upload or daemon access."""
import argparse
from pathlib import Path
import shutil


def main():
    parser=argparse.ArgumentParser();parser.add_argument('output');args=parser.parse_args()
    target=Path(args.output).resolve()
    if target.exists():raise ValueError('输出目录已存在；请选择新的隔离目录。')
    here=Path(__file__).resolve().parent
    if target.is_relative_to(here) or target.is_relative_to(here.parents[1]/'omniagent'):
        raise ValueError('输出目录不能位于插件或SDK源码内部。')
    shutil.copytree(here,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copytree(here.parents[1]/'omniagent',target/'vendor'/'omniagent',
                    ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    print('Built local plugin:',target)


if __name__=='__main__':main()
