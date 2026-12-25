#!/usr/bin/env bash
set -Eeuo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(git -C "$HERE" rev-parse --show-toplevel)"
BRANCH=review/tactic001-20261225
ARCHIVE="${1:-/mnt/pci1_hp/Projects/VCMI-NeuralAI/archives/tactic001-20261225-204229-287479.tar.gz}"
cd "$REPO"
test -z "$(git status --porcelain)"
test "$(git remote get-url origin | sed -E 's#\\.git$##')" = "https://github.com/kakavan/VCMI-NeuralAI" || {
    echo 'Expected HTTPS origin kakavan/VCMI-NeuralAI; use the documented review checkout.' >&2; exit 1;
}
REMOTE="$(git ls-remote --heads origin "refs/heads/$BRANCH" | awk '{print $1}')"
test -n "$REMOTE"
test "$(git rev-parse HEAD)" = "$REMOTE" || { echo 'Review checkout is not current; fetch the review branch first.' >&2; exit 1; }
python3 - "$ARCHIVE" "$REPO" <<'PY'
import hashlib,json,sys,tarfile,io,gzip,re
from pathlib import Path
src=Path(sys.argv[1]);repo=Path(sys.argv[2])
def sha(b):return hashlib.sha256(b).hexdigest()
expected='12721fe7a7f816d77f9c4cdfbf0e848c73b7cc68b14fe673c4b3064f327ca5e1'
with src.open('rb') as f:
    assert hashlib.file_digest(f,'sha256').hexdigest()==expected,'archive hash mismatch'
out=repo/'review-evidence/tactic001'
assert not out.exists(),'evidence directory already exists'
top={'report.json','candidate-model.json','selection.json','development-samples.json','root-features.json'}
proof={'result.json','cold-decisions.jsonl','suffix-actions.txt','suffix-terminal.txt','isolation.txt','reseed.json','root-roll.json'}
lane_re=re.compile(r'(development|exam)-r[0-9]+-a[0-9]+-s[0-9]+-(greedy|margin051)')
selected={};requests={};lanes={};topdata={}
with tarfile.open(src,'r|gz') as t:
    for m in t:
        if not m.isfile():continue
        name=m.name.removeprefix('./');parts=name.split('/')
        if name in top:
            assert name not in topdata
            topdata[name]=t.extractfile(m).read()
        elif len(parts)==2 and lane_re.fullmatch(parts[0]) and parts[1] in proof|{'root-request.json'}:
            lane,file=parts;raw=t.extractfile(m).read()
            assert file not in lanes.setdefault(lane,{})
            lanes[lane][file]=sha(raw)
            if file=='root-request.json':
                root=lane.split('-')[1]
                if root in requests:assert requests[root]==raw,'root request differs'
                else:requests[root]=raw
            else:selected[name]=raw
assert set(topdata)==top and len(lanes)==400 and len(requests)==5
report=json.loads(topdata['report.json'])
assert sha(topdata['report.json'])=='6b2188dba4c3cbdf1729d54163c6f93f4b0cd3de55903109ab8be6822ca57287'
assert report['status']=='TACTIC001_EXPERIMENT_COMPLETE'
assert len(report['development'])==240 and len(report['exam'])==160
for key,name in [('candidate_sha256','candidate-model.json'),('selection_sha256','selection.json'),('features_sha256','root-features.json')]:
    assert report[key]==sha(topdata[name])
expected_lanes=set()
for phase in ('development','exam'):
    for row in report[phase]:
        lane=f"{phase}-r{row['root']}-a{row['action']}-s{row['seed']}-{row['policy']}"
        assert lane not in expected_lanes
        expected_lanes.add(lane)
        assert set(lanes[lane])==proof|{'root-request.json'}
        assert lanes[lane]['root-request.json']==report['menus'][str(row['root'])]['request_sha256']
        receipt=json.loads(selected[lane+'/result.json'])
        assert all(receipt[k]==v for k,v in row.items() if k!='wall_seconds')
        assert selected[lane+'/isolation.txt']==b'R1B_ORIGINAL_UNCHANGED prefix_executed=0\n'
assert set(lanes)==expected_lanes
out.mkdir(parents=True)
for name,raw in topdata.items():(out/name).write_bytes(raw)
for root,raw in requests.items():(out/(root+'-request.json')).write_bytes(raw)
with (out/'native-proof.tar.gz').open('wb') as f:
    with gzip.GzipFile(fileobj=f,mode='wb',mtime=0,filename='') as gz:
        with tarfile.open(fileobj=gz,mode='w|') as t:
            for name,raw in sorted(selected.items()):
                info=tarfile.TarInfo(name);info.size=len(raw);info.mode=0o644
                t.addfile(info,io.BytesIO(raw))
(out/'source-archive.sha256').write_text(expected+'  '+src.name+'\n')
(out/'proof-index.json').write_text(json.dumps(lanes,sort_keys=True,separators=(',',':'))+'\n')
files=sorted(out.iterdir())
(out/'SHA256SUMS').write_text(''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in files))
print('REVIEW_EXPORT_OK',len(lanes),'lanes',sum(p.stat().st_size for p in out.iterdir()),'bytes')
PY
(cd review-evidence/tactic001 && sha256sum -c SHA256SUMS)
git add -- review-evidence/tactic001
git diff --cached --stat
git commit -m "Publish TACTIC001 verified evidence for independent review"
git push origin "HEAD:refs/heads/$BRANCH"
echo "REVIEW_EVIDENCE_PUBLISHED https://github.com/kakavan/VCMI-NeuralAI/tree/$BRANCH/review-evidence/tactic001"
