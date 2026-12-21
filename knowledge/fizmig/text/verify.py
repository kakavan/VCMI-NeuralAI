#!/usr/bin/env python3
import hashlib, json, re
from pathlib import Path
root=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
def require(ok, msg):
    if not ok: raise SystemExit(msg)
m=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
require(m['source_sha256']=='2994295be1cc739f420700aa63674462119332a7fd1aeae095cc47852d6a9b55','Wrong source')
for name,expected in m['files'].items():
    require(sha((root/name).read_bytes())==expected,'File checksum mismatch: '+name)
records=[json.loads(line) for line in (root/'pages.jsonl').read_text(encoding='utf-8').splitlines()]
require([r['page'] for r in records]==list(range(1,744)),'Missing/reordered/duplicate pages')
for r in records: require(sha(r['text'].encode())==r['sha256'],f"Page checksum mismatch {r['page']}")
sections=json.loads((root/'sections.json').read_text(encoding='utf-8'))
require(len(sections)==66,'Wrong section count')
seen=[]
pat=re.compile(r'^## Страница (\d+)\n\n[^\n]*\n\n(`{3,})\n(.*?)\n\2\n',re.M|re.S)
for section in sections:
    found=pat.findall((root/section['path']).read_text(encoding='utf-8'))
    nums=[int(n) for n,_,_ in found]
    require(nums==list(range(section['page_start'],section['page_end']+1)), 'Wrong page range '+section['path'])
    for n,_,text in found: require(text==records[int(n)-1]['text'],f'Markdown/JSONL mismatch {n}')
    seen.extend(nums)
require(seen==list(range(1,744)),'Section coverage mismatch')
require(sum(len(r['text']) for r in records)==m['characters']==2384585,'Wrong text size')
require(len(json.loads((root/'bookmarks.json').read_text(encoding='utf-8')))==406,'Wrong bookmark count')
print('PASS: 743/743 pages, 66/66 Markdown sections, 406 bookmarks, exact text equality and file hashes.')
