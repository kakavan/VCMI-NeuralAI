"""Verify the new decoder against previously accepted real fights, without modifying them."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from tempo030 import inspect,require

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);a=p.parse_args()
    base=a.root/"data/night029/20261221T213021Z-1251373"
    cases=[(1,2900066,"baseline"),(2,2900074,"shoot"),(3,2900082,"guard_approach")]
    with tempfile.TemporaryDirectory(prefix="night030-preflight-") as tmp:
        for i,(batch,seed,tag) in enumerate(cases):
            folder=base/f"batch-{batch:06d}"
            r=json.loads((folder/"report.json").read_text())
            require(r["facts"]["status"]=="PASS" and r["task_commit"]=="b61d4fdd2d9e00bf7dacb081cc8d95aefc6a0253","unexpected reference report")
            lane_path=folder/f"seed-{seed}"
            lane=json.loads((lane_path/"lane.json").read_text())
            require(lane["status"]=="PASS","reference lane")
            root=None
            if tag=="shoot":
                label=json.loads((lane_path/"dataset/labels.json").read_text())
                action=next(v["action"] for v in label["labels"] if v["type"]==4)
                row=next(v for v in lane["runs"] if v.get("action")==action and v.get("control") is False)
                root=label["step"]
            else:
                row=next(v for v in lane["runs"] if v["job"]==tag)
            require(row["status"]=="PASS" and row["completion"]=="terminal","reference run")
            src=lane_path/row["job"]/"battle"
            dst=Path(tmp)/str(i);dst.mkdir()
            for name in ("trace.jsonl","result.json","observations.jsonl.gz"):shutil.copy2(src/name,dst/name)
            stats,action=inspect(dst,row,root)
            if tag=="shoot":require(action["next_action_type"]==4 and "attack_target" in action,"shoot evidence")
            print("REAL_TEMPO_PREFLIGHT_PASS",seed,tag,json.dumps(stats["final_net_loss_pct"]),flush=True)
    print("REAL_TEMPO_PREFLIGHT_COMPLETE",flush=True)
if __name__=="__main__":main()
