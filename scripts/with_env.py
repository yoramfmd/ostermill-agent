"""Load only OPENAI_API_KEY from a specified local .env into a child process.

Does not source shell code, expand variables, print secrets or load unrelated keys.
Usage: python3 scripts/with_env.py /path/to/.env -- python3 -m ostermill ...
"""
import os
from pathlib import Path
import shlex
import subprocess
import sys

def main():
    if len(sys.argv)<4 or sys.argv[2]!='--':
        raise SystemExit('Usage: with_env.py /path/to/.env -- command [arguments...]')
    key=None
    for raw in Path(sys.argv[1]).read_text().splitlines():
        line=raw.strip().removeprefix('export ')
        name,sep,value=line.partition('=')
        if sep and name.strip()=='OPENAI_API_KEY':
            values=shlex.split(value,comments=True,posix=True)
            if len(values)!=1 or not values[0]: raise SystemExit('Invalid or empty OPENAI_API_KEY in env file')
            key=values[0]
    if key is None: raise SystemExit('OPENAI_API_KEY was not found in the selected env file')
    env=dict(os.environ);env['OPENAI_API_KEY']=key
    raise SystemExit(subprocess.run(sys.argv[3:],env=env).returncode)

if __name__=='__main__':main()
