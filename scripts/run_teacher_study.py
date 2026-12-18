"""Keep experiments sequential so they never compete for the same machine."""
import json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'experiments'/'data'
out.mkdir(exist_ok=True)
for part in ['joint','download','course']:
    directory=out/part
    if directory.exists():
        expected={'joint':162,'download':54,'course':9}[part]
        results=directory/'results.json'
        if results.exists() and len(json.loads(results.read_text()))==expected:
            print('ALREADY_COMPLETE '+part,flush=True);continue
        raise SystemExit('Refuse to overwrite an incomplete or existing experiment: '+str(directory))
    print('START '+part,flush=True)
    with (out/(part+'.log')).open('wb') as log:
        subprocess.run([sys.executable,str(ROOT/'experiments'/'teacher_study.py'),
                        '--part',part,'--output',str(directory)],stdout=log,stderr=subprocess.STDOUT,check=True)
    print('COMPLETE '+part,flush=True)
