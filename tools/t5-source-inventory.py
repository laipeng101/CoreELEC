"""Inventory the T5 source inputs. Never run build scripts in unpacked archives."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

base = Path.cwd()
out = base / 'reports'
out.mkdir(exist_ok=True)
inputs = base / 'sources'
seen = {}
archives = {}
extra = {}
duplicates = {}
for pkg in sorted(inputs.iterdir()):
    if not pkg.is_dir():
        continue
    archives[pkg.name] = []
    for item in sorted(pkg.iterdir()):
        if item.is_dir() or item.is_symlink() or item.name.endswith(('.sha256','.sha512','.md5','.url')):
            continue
        if item.name.endswith(('.tar', '.tar.gz', '.tar.xz', '.tar.bz2', '.tar.lz', '.tgz', '.tbz2', '.txz', '.tar.zst', '.zip', '.tar.lzma', '.tar.bz', '.tar.lzo')):
            with item.open('rb') as f:
                h = hashlib.file_digest(f,'sha256').hexdigest()
            if h in seen:
                duplicates[str(item.relative_to(inputs))] = seen[h]
            else:
                seen[h] = str(item.relative_to(inputs))
                archives[pkg.name].append(item)
        else:
            extra[str(item.relative_to(inputs))] = item.stat().st_size

def scan(path):
    raw = subprocess.check_output([str(base/'bin/scc'), '--no-gitignore','--no-ignore','--no-scc-ignore','--format','json',str(path)])
    return {x['Name']:[x[k] for k in ('Code','Lines','Comment','Blank','Count')] for x in json.loads(raw) or []}

def count(name):
    data = {}
    failures = []
    def add(label, path):
        data[label] = scan(path)
    if name in ('linux','coreelec-tree','linux-stock'):
        add(name, base/name)
    else:
        add('direct',inputs/name)
        for arc in archives[name]:
            with tempfile.TemporaryDirectory() as tmp:
                p = subprocess.run(['bsdtar','--no-same-owner','--no-same-permissions','-xf',str(arc),'-C',tmp],
                                   stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
                if p.returncode:
                    failures.append([arc.name,p.returncode,p.stderr.decode(errors='replace')[:300]])
                add(arc.name,tmp)
    print(name, sum(row[0] for tree in data.values() for row in tree.values()), list(data),failures,flush=True)
    return name,dict(data=data,errors=failures)

with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    results = dict(pool.map(count,['linux','linux-stock','coreelec-tree']+sorted(set(archives)-{'linux'})))
result = dict(packages=results,duplicates=duplicates,other=extra)
(out/'lines.json').write_text(json.dumps(result,sort_keys=True))
print('Duplicates',duplicates)
print('Other',extra)
print('Problems',[(k,v['errors']) for k,v in results.items() if v['errors']])
