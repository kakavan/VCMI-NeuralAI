#!/usr/bin/env python3
"""Build and search a local, page-preserving FizMiG text catalog."""
import argparse
import hashlib
import json
import re
from pathlib import Path

HASH = '2994295be1cc739f420700aa63674462119332a7fd1aeae095cc47852d6a9b55'
SOURCE = 'https://homm-hub.com/fizmig-v2.94.pdf'
STARTS = (1,5,8,37,53,58,61,78,116,119,137,161,166,168,195,209,212,215,221,250,251,253,268,272,274,362,366,370,374,399,430,448,455,472,499,514,519,523,540,545,547,551,555,562,569,571,575,579,581,584,586,592,597,603,617,620,641,684,690,698,704,715,725,728,733,742,744)

def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def build(pdf, out):
    import fitz
    with pdf.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != HASH:
            raise SystemExit('Wrong PDF version or corrupt file')
    if out.exists():
        raise SystemExit('Output already exists; choose a fresh directory')
    with fitz.open(pdf) as doc:
        if len(doc) != 743:
            raise SystemExit('Unexpected page count')
        records = []
        for n, page in enumerate(doc, 1):
            text = page.get_text('text', sort=False)
            records.append(dict(page=n, text=text, sha256=digest(text)))
    if any(not r['text'].strip() for r in records):
        raise SystemExit('Empty page text; review extraction')
    out.mkdir(parents=True)
    sections = out/'sections'
    sections.mkdir()
    toc = ['# FizMiG 2.94 — локальная текстовая копия', '', 'AmberSoler, © 2006–2026. [Оригинал]('+SOURCE+').', '', 'Автоматическое извлечение текста; цвета, иллюстрации и структура таблиц не сохранены. Сверяйте PDF. Не публикуйте без разрешения.', '']
    for first,last_excl in zip(STARTS,STARTS[1:]):
        name = f'p{first:03}-{last_excl-1:03}.md'
        body = ['# FizMiG 2.94 — страницы '+str(first)+'–'+str(last_excl-1), '', 'AmberSoler, © 2006–2026. [Оригинал]('+SOURCE+f'#page={first}).', '', 'Не проверенная вручную выгрузка текстового слоя.', '']
        for r in records[first-1:last_excl-1]:
            text = r['text']
            fence = '`' * max(3, 1+max((len(m) for m in re.findall(r'`+',text)), default=0))
            body.extend([f'## Страница {r["page"]}', '', f'[PDF]({SOURCE}#page={r["page"]}) · SHA-256 текста: `{r["sha256"]}`', '', fence, text, fence, ''])
        (sections/name).write_text('\n'.join(body), encoding='utf-8')
        toc.append(f'- [Страницы {first}–{last_excl-1}](sections/{name})')
    (out/'README.md').write_text('\n'.join(toc)+'\n', encoding='utf-8')
    with (out/'pages.jsonl').open('w', encoding='utf-8') as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False)+'\n')
    print(f'{len(records)} pages; {len(STARTS)-1} sections (including front matter); {sum(len(r["text"]) for r in records)} characters')

def search(root, query, limit):
    words = list(dict.fromkeys(re.findall(r'\w+', query.casefold())))
    if not words or not 1 <= limit <= 12:
        raise SystemExit('Provide search terms and limit 1–12')
    with (root/'pages.jsonl').open(encoding='utf-8') as f:
        records = [json.loads(line) for line in f]
    if [r['page'] for r in records] != list(range(1,744)) or any(digest(r['text']) != r['sha256'] for r in records):
        raise SystemExit('Catalog integrity check failed')
    hits = []
    for r in records:
        text = r['text'].casefold()
        counts = [text.count(w) for w in words]
        if all(counts):
            hits.append((sum(min(n,10) for n in counts), r))
    hits.sort(key=lambda hit:(-hit[0], hit[1]['page']))
    return [dict(source='FZM294-PDF', source_sha256=HASH, review_original=True, url=f'{SOURCE}#page={r["page"]}', **r) for _,r in hits[:limit]]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest='cmd', required=True)
    b = s.add_parser('build')
    b.add_argument('--pdf', type=Path, required=True)
    b.add_argument('--out', type=Path, required=True)
    q = s.add_parser('search')
    q.add_argument('--index', type=Path, required=True)
    q.add_argument('query')
    q.add_argument('--limit', type=int, default=3)
    a = p.parse_args()
    if a.cmd == 'build': build(a.pdf,a.out)
    else: print(json.dumps(search(a.index,a.query,a.limit), ensure_ascii=False, indent=2))

if __name__ == '__main__': main()
