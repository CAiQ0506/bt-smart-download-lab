"""Reproduce the intelligent client from the preserved basic sources and patch.

The destination must not already exist. Existing source trees are never removed.
"""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
root=Path(__file__).resolve().parents[1]
p.add_argument('--basic',type=Path,default=root/'vendor/basic')
p.add_argument('--destination',type=Path,required=True)
a=p.parse_args();destination=a.destination.resolve()
if destination.exists():p.error('Use a fresh destination; existing directories are retained')
shutil.copytree(a.basic,destination,ignore=shutil.ignore_patterns('*.o','ttorrent','test_client','test_strategy','test_smart','__pycache__'))
patch=root/'patches/smart.patch'
subprocess.run(['git','apply','--check',str(patch)],cwd=destination,check=True)
subprocess.run(['git','apply','--whitespace=nowarn',str(patch)],cwd=destination,check=True)
(destination/'.smart-patch').write_text(hashlib.sha256(patch.read_bytes()).hexdigest()+'\n')
subprocess.run(['make','-j4','ttorrent','test'],cwd=destination,check=True)
print(json.dumps({'destination':str(destination),'patch_sha256':hashlib.sha256(patch.read_bytes()).hexdigest()}))
