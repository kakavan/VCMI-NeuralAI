"""G001 immutable published snapshot audit. Read-only with respect to battle data."""
import gzip
import json
import math
from pathlib import Path
import statistics
import subprocess
from collections import Counter
from audit029 import require,sha,digest,graph_schema,POLICIES,SEEDS
from canonical031 import normalize
SNAPSHOT="b413811cbebc6e3816b266541238785dd22e82a4"

def git(*args):
    return subprocess.check_output(["git","-C",str(Path(__file__).resolve().parent),*args],timeout=120)

def audit(root, snapshot=SNAPSHOT, prefixes=("research/control/reports/NIGHT029","research/control/reports/NIGHT030"), expected_batches=28, expected_counts=(104,2928,11712), min_unique=40, min_validation=5):
    paths=git("ls-tree","--full-tree","-r","--name-only",snapshot,*prefixes).decode().splitlines()
    reports=[]
    for path in paths:
        if not path.endswith("/report.json"):continue
        r=json.loads(git("show",snapshot+":"+path))
        if r["facts"]["status"]=="PASS":reports.append(r)
    print("SNAPSHOT_REPORTS",len(paths),"PASS",len(reports),flush=True)
    require(len(reports)==expected_batches,f"published snapshot batch count: expected {expected_batches}, got {len(reports)}")
    states=[];seen_initial={};seen_root={};duplicates=[];ns=None;es={}
    counts=Counter()
    for r in reports:
        f=r["facts"];base=root/"data/night032"/r["session"]/r["batch_id"]
        require(r["experiment"]=="NIGHT032","wrong experiment")
        require(r["original_data_unchanged"] is True,"original data gate")
        require(json.loads((base/"report.json").read_text())==r,"local/published report mismatch")
        manifest_path=base/"manifest.json"
        require(digest(manifest_path)==r["manifest_sha256"],"manifest hash")
        manifest=json.loads(manifest_path.read_text())
        def checked(p):
            key=str(p.relative_to(base));raw=p.read_bytes()
            require(manifest[key]=={"size":len(raw),"sha256":sha(raw)},"manifest mismatch "+key)
            return raw
        batch_roots=0;batch_actions=0
        for lane in f["lanes"]:
            meta=lane.get("label")
            if lane["status"]!="PASS" or not meta or not meta["complete"]:continue
            batch_roots+=1;batch_actions+=meta["legal_actions"]
            folder=base/f"seed-{lane['seed']}"
            saved=json.loads(checked(folder/"lane.json"))
            require(saved["status"]=="PASS" and saved["label"]==meta,"lane metadata")
            raw=checked(folder/"dataset/graph.json")
            labelraw=checked(folder/"dataset/labels.json")
            require(sha(raw)==meta["state_sha256"] and sha(labelraw)==meta["label_sha256"],"dataset hash")
            lab=json.loads(labelraw)
            for k in ("id","split","target","seed","step","state_sha256","initial_sha256","reference_fingerprint","baseline_action","legal_actions","complete"):
                require(lab[k]==meta[k],"label metadata "+k)
            ref=folder/"baseline/battle"
            trace=[json.loads(line) for line in checked(ref/"trace.jsonl").splitlines()]
            d=trace[2+2*(lab["step"]-1)]
            require(trace[1]["sha256"]==lab["initial_sha256"] and d["sha256"]==lab["state_sha256"] and d["chosen"]==lab["baseline_action"],"reference root")
            # Verify compressed baseline against manifest before reading the initial/root observations.
            checked(ref/"observations.jsonl.gz")
            with gzip.open(ref/"observations.jsonl.gz","rb") as stream:
                initial=stream.readline()
                require(initial.endswith(b"\n") and sha(initial[:-1])==lab["initial_sha256"],"initial frame")
                rootline=initial
                for _ in range(lab["step"]-1):rootline=stream.readline()
                require(rootline==raw+b"\n","root frame")
            g=json.loads(normalize(raw))
            initial_key=sha(normalize(initial[:-1]));root_key=sha(normalize(raw))
            ids=g["active_action_ids"]
            require(len(ids)==len(set(ids))==lab["legal_actions"] and all(type(i) is int and 0<=i<len(g["nodes"]["Action"]) for i in ids),"legal set")
            require(ids==d["legal_ids"]==[x["action"] for x in lab["labels"]],"action order")
            control=json.loads(checked(folder/"control/supervisor.json"))
            baseline=json.loads(checked(folder/"baseline/supervisor.json"))
            def lifecycle(row):
                require(row["status"]=="PASS" and row["returncode"]==0 and all(row[k] is False for k in ("timeout","forced_cleanup","leftover_group","group_present_after_cleanup")),"worker lifecycle")
                require(row["completion"]=="terminal","nonterminal")
            lifecycle(control);lifecycle(baseline)
            require(control["fingerprint"]==baseline["fingerprint"]==lab["reference_fingerprint"] and baseline["initial"]==lab["initial_sha256"],"control")
            runs={v["job"]:v for v in saved["runs"]}
            expected={"baseline","control"}
            action_counts=Counter()
            for item in lab["labels"]:
                act=item["action"];kind=item["type"]
                require(kind==d["action_types"][str(act)] and kind in range(5),"action type")
                action_counts[str(kind)]+=1
                require(set(item["by_policy"])==set(POLICIES),"policies")
                for policy in POLICIES:
                    z=item["by_policy"][policy]
                    require(z["complete"] is True and z["terminal"]==len(SEEDS) and [o["seed"] for o in z["outcomes"]]==list(SEEDS),"rollout coverage")
                    for o in z["outcomes"]:
                        tag=f"a{act}-{policy}-s{o['seed']}"
                        expected.add(tag)
                        rr=json.loads(checked(folder/tag/"supervisor.json"))
                        lifecycle(rr)
                        require(rr==runs[tag] and rr["action"]==act and rr["continuation_policy"]==policy and rr["continuation_seed"]==o["seed"] and rr["control"] is False,"rollout join")
                        require(rr["initial"]==lab["initial_sha256"],"rollout initial")
                        for k in ("completion","enemy_loss_pct","own_loss_pct","win"):
                            require(rr[k]==o[k],"outcome mismatch")
                        require(rr["fingerprint"]==o["trace_fingerprint"],"fingerprint mismatch")
                        require(all(type(o[k]) in (int,float) and math.isfinite(o[k]) for k in ("enemy_loss_pct","own_loss_pct")),"finite outcomes")
                    for k in ("enemy","own"):
                        require(math.isclose(z[k+"_mean_pct"],statistics.mean(o[k+"_loss_pct"] for o in z["outcomes"]),abs_tol=1e-10),"mean mismatch")
                    require(z["wins"]==sum(o["win"] is True for o in z["outcomes"]),"wins")
            require(set(runs)==expected and len(saved["runs"])==len(expected),"run inventory")
            require({str(i):action_counts[str(i)] for i in range(5)}==meta["action_types"],"action type counts")
            counts["audited_roots"]+=1;counts["audited_actions"]+=len(ids);counts["audited_rollouts"]+=4*len(ids)
            n,e=graph_schema(g)
            if ns is None:ns=n
            require(ns==n,"node schema")
            for k,w in e.items():
                if w is not None:
                    require(k not in es or es[k]==w,"edge schema")
                    es[k]=w
            # Exclude every member of a repeated initial/root group, not just later copies.
            rec={"graph":g,"label":lab,"initial":initial_key,"root":root_key,"family":f["mode"],"experiment":r["experiment"],"session":r["session"],"batch":r["batch_id"]}
            sc=json.loads(checked(folder/"scenario.json"))
            require(sc==lane["scenario"]==saved["scenario"] and sc["split"]==lab["split"] and sc["variant"] in range(4),"scenario evidence")
            require((sc["variant"]==3)==(lab["split"]=="validation"),"family split")
            tempo=json.loads(checked(folder/"dataset/tempo-labels.json"))
            require(tempo["schema"]==1 and tempo["state_sha256"]==meta["state_sha256"] and tempo["label_sha256"]==meta["label_sha256"],"tempo provenance")
            rec.update(scenario=sc,tempo=tempo,branch_steps={k:v["steps"] for k,v in runs.items() if k.startswith("a")})
            states.append(rec)
            seen_initial[initial_key]=seen_initial.get(initial_key,0)+1
            seen_root[root_key]=seen_root.get(root_key,0)+1
        require(batch_roots==f["complete_roots"] and batch_actions==f["labeled_actions"],"batch label count")
        print("AUDIT_BATCH",r["session"],r["batch_id"],batch_roots,batch_actions,flush=True)
    require(counts==dict(zip(("audited_roots","audited_actions","audited_rollouts"),expected_counts)),"snapshot totals")
    unique=[]
    for x in states:
        if seen_initial[x["initial"]]>1 or seen_root[x["root"]]>1:
            duplicates.append(x["label"]["id"])
        else:unique.append(x)
    require(len(unique)>=min_unique,"insufficient unique positions")
    # Keep historical development/validation split. Canonical duplicates removed globally.
    require(all(x["label"]["split"] in ("development","validation") for x in unique),"split")
    require(sum(x["label"]["split"]=="validation" for x in unique)>=min_validation,"validation too small")
    return unique,ns,es,dict(counts),duplicates
