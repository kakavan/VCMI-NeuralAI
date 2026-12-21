#!/usr/bin/env python3
"""Local FizMiG source index. Never execute XLSM macros; do not commit generated data."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

PDF_HASH = '2994295be1cc739f420700aa63674462119332a7fd1aeae095cc47852d6a9b55'
XLS_HASH = 'e1b4557e6c4196c01b3111842423eb2c91e15244d58fb8ec6a317d0d770c2539'
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def verify(path, expected):
    with path.open('rb') as f:
        actual = hashlib.file_digest(f, 'sha256').hexdigest()
    if actual != expected:
        raise SystemExit(f'SHA-256 mismatch: {path.name}: {actual}')
    return actual


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def build(pdf, xlsm, out):
    import fitz
    verify(pdf, PDF_HASH)
    verify(xlsm, XLS_HASH)
    if out.exists():
        raise SystemExit('Output directory already exists; choose a new one.')
    with fitz.open(pdf) as doc, ZipFile(xlsm) as book:
        toc = doc.get_toc()
        sheets = ET.fromstring(book.read('xl/workbook.xml')).findall('m:sheets/m:sheet', NS)
        if len(doc) != 743 or len(toc) != 406 or len(sheets) != 82:
            raise SystemExit('Source structure differs from expected version')
        if any(not 1 <= b[2] <= len(doc) for b in toc):
            raise SystemExit('Invalid bookmark page')
        out.mkdir(parents=True)
        dump(out/'bookmarks.json', [{'id': f'FZM294-B{i:03}', 'level': a, 'title': b, 'page': c} for i,(a,b,c) in enumerate(toc,1)])
        dump(out/'sheets.json', [{'source':'FZM290-XLSM','name':s.attrib['name'],'state':s.attrib.get('state','visible')} for s in sheets])
        empty = []
        with (out/'pages.jsonl').open('w', encoding='utf-8') as f:
            for i,page in enumerate(doc,1):
                text = page.get_text('text', sort=False)
                if not text.strip(): empty.append(i)
                record = {'source':'FZM294-PDF','sha256':PDF_HASH,'pdf_page':i,'text':text,'review_original':True}
                f.write(json.dumps(record, ensure_ascii=False)+'\n')
        dump(out/'manifest.json', {'pdf_sha256':PDF_HASH,'xlsm_sha256':XLS_HASH,'pages':len(doc),'bookmarks':len(toc),'sheets':len(sheets),'empty_text_pages':empty,'extraction':'Unreviewed text layer; images, table alignment, color, formulas and version distinctions require original-page review.'})
    print(f'Indexed {len(toc)} bookmarks, 743 pages, {len(sheets)} sheets; text-empty pages: {empty}')


def pages(root, start, end):
    if not 1 <= start <= end <= 743 or end-start+1 > 12:
        raise SystemExit('Choose 1–12 pages within 1–743 per request')
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    if manifest['pdf_sha256'] != PDF_HASH:
        raise SystemExit('Index source mismatch')
    selected = []
    with (root/'pages.jsonl').open(encoding='utf-8') as f:
        for line in f:
            rec = json.loads(line)
            if start <= rec['pdf_page'] <= end:
                if rec['sha256'] != PDF_HASH: raise SystemExit('Record source mismatch')
                selected.append(rec)
    if [r['pdf_page'] for r in selected] != list(range(start,end+1)):
        raise SystemExit('Missing, duplicate or reordered pages')
    print(json.dumps(selected, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('--pdf', type=Path, required=True)
    b.add_argument('--xlsm', type=Path, required=True)
    b.add_argument('--out', type=Path, required=True)
    q = sub.add_parser('pages')
    q.add_argument('--index', type=Path, required=True)
    q.add_argument('start', type=int)
    q.add_argument('end', type=int)
    a = p.parse_args()
    if a.cmd == 'build': build(a.pdf,a.xlsm,a.out)
    else: pages(a.index,a.start,a.end)


if __name__ == '__main__':
    main()
