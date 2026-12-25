#!/usr/bin/env python3
"""Compact control evidence, not graph dumps or binaries."""
import hashlib,json,shutil,sys
from pathlib import Path
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
def decisions(path):
    if not path.is_file():return None
    with path.open() as f:
        rows=[json.loads(line) for line in f]
    return [{'turn':r['turn'],'chosen':r['chosen'],'canonical_sha256':r['canonical_sha256'],
             'signature_sha256':digest({k:v for k,v in r.items() if k not in ('graph_sha256','chosen')})} for r in rows]
def main():
    run,pack=map(Path,sys.argv[1:])
    for name in ('gate-positions.json','reseed-check.json'):
        p=run/name
        if p.is_file():shutil.copy2(p,pack/name)
    evidence={}
    errors=[]
    selected=run/'gate-positions.json'
    if selected.is_file():
        for p in json.loads(selected.read_text()):
            try:
                b=Path(p['battle'])
                evidence['reference-'+p['id']]={'decisions':decisions(b/'decisions.jsonl'),
                  'result':json.loads((b/'result.json').read_text())}
            except Exception as e:errors.append(str(e))
    for directory in sorted(run.glob('reseed-*/battles/*')):
        if not directory.is_dir():continue
        key=directory.parent.parent.name+'/'+directory.name
        item={}
        evidence[key]=item
        try:item['decisions']=decisions(directory/'battle/decisions.jsonl')
        except Exception as e:errors.append(key+': '+str(e))
        for name in ('lifecycle.json','battle/result.json','battle/reseed.json','battle/root-roll.json','battle/round-limit.json'):
            path=directory/name
            if path.is_file():
                try:item[name]=json.loads(path.read_text())
                except Exception as e:errors.append(key+': '+str(e))
        if not (directory/'lifecycle.json').is_file():
            path=directory/'process.log'
            if path.is_file():
                with path.open('rb') as f:
                    f.seek(max(0,path.stat().st_size-16000))
                    item['process_tail']=f.read().decode(errors='replace')
    (pack/'gate-evidence.json').write_text(json.dumps({'cases':evidence,'packing_errors':errors},indent=1)+'\n')
    print('GATE_EVIDENCE',len(evidence),'errors',len(errors))
    if errors:raise SystemExit(1)
if __name__=='__main__':main()
