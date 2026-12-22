"""Read-only post-batch tempo audit using the pinned V15 decoder.
No engine run, no change to terminal labels or reward."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics

FIELDS=("ARMY_VALUE_NOW_REL0","ARMY_HP_NOW_REL","DMG_RECEIVED_NOW_REL","DMG_DEALT_NOW_REL","VALUE_LOST_NOW_REL")

def require(ok,msg):
    if not ok:raise ValueError(msg)

def dump(path,obj):
    tmp=path.with_suffix(".tmp")
    with tmp.open("x") as f:json.dump(obj,f,sort_keys=True,allow_nan=False);f.write("\n")
    tmp.replace(path)

def summary(series,root=None):
    require(bool(series) and series[0]["step"]==0,"missing initial")
    initial=series[0]["value"]
    require(len(initial)==2 and min(initial)>0,"initial value")
    def net(s,base=initial):
        return [100*(base[i]-s["value"][i])/base[i] for i in range(2)]
    def window(start):
        origin=series[start]
        base=origin["value"]
        data=series[start+1:]
        def loss(s):
            # Express changes in percentage points of original army value.
            return [100*(base[i]-s["value"][i])/initial[i] for i in range(2)]
        first=next((s for s in data if any(v>0 for v in s["damage_received"])),None)
        first_side=None if first is None else "both" if all(v>0 for v in first["damage_received"]) else "own" if first["damage_received"][0]>0 else "enemy"
        checkpoints={}
        for n in (1,3,5,10):
            if len(data)>=n:
                checkpoints[str(n)]={"step":data[n-1]["step"],"loss_pct_initial":loss(data[n-1])}
        rounds={}
        for s in data:rounds[str(s["round"])]=dict(step=s["step"],loss_pct_initial=loss(s))
        return {"first_observed_damage":None if first is None else {"step":first["step"],"side_receiving":first_side,"damage_received_rel":first["damage_received"]},
                "checkpoints":checkpoints,"last_observation_by_round":rounds,
                "max_observed_damage_received_rel":[max((s["damage_received"][i] for s in data),default=0) for i in range(2)],
                "max_net_value_drop_pct_initial":[max([0.0]+[100*(series[j-1]["value"][i]-series[j]["value"][i])/initial[i] for j in range(start+1,len(series))]) for i in range(2)]}
    out={"battle":window(0),"final_net_loss_pct":net(series[-1])}
    if root is not None:
        require(type(root) is int and 1<=root<len(series),"root outside series")
        out["from_root"]=window(root-1)
    return out

def inspect(path,row,root):
    from vcmi_gym.envs.v15.vcmi_env import Player, Global, Unit, Action
    from tactical_policy028 import edges,features
    rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
    result=json.loads((path/"result.json").read_text())
    require(len(rows)==3+2*result["steps"] and row["steps"]==result["steps"],"trace length")
    hashes=[rows[1]["sha256"]]+[t["sha256"] for t in rows[3:-1:2]]
    decisions=rows[2:-1:2]
    series=[];root_action=None
    with gzip.open(path/"observations.jsonl.gz","rb") as f:
        for i,h in enumerate(hashes):
            raw=f.readline()
            require(raw.endswith(b"\n") and hashlib.sha256(raw[:-1]).hexdigest()==h,"frame hash")
            obs=json.loads(raw)
            ps=Player.decode_many(obs["nodes"]["Player"])
            require(len(ps)==2 and {p.BATTLE_SIDE for p in ps}=={0,1},"player sides")
            ordered=sorted(ps,key=lambda p:p.BATTLE_SIDE)
            values={k:[getattr(p,k) for p in ordered] for k in FIELDS}
            require(all(math.isfinite(v) for vs in values.values() for v in vs),"nonfinite player")
            item={"step":i,"round":Global.decode_one(obs["nodes"]["Global"][0]).BATTLE_ROUND,"value":values["ARMY_VALUE_NOW_REL0"],"damage_received":values["DMG_RECEIVED_NOW_REL"],"decoded_player":values}
            if i<len(decisions):
                d=decisions[i]
                require(obs["active_action_ids"]==d["legal_ids"],"legal list")
                kind={int(k):v for k,v in d["action_types"].items()}
                chosen=d["chosen"]
                require(int(Action.decode_one(obs["nodes"]["Action"][chosen]).ACTION_TYPE)==kind[chosen],"chosen type mismatch")
                item["next_action_type"]=kind[chosen]
                if kind[chosen] in (3,4):
                    a=features(obs,[chosen],kind)[chosen]
                    units=Unit.decode_many(obs["nodes"]["Unit"])
                    owners={u:p for p,u,_ in edges(obs,("Player","Owns","Unit"))}
                    require(a["target"] in owners,"target ownership")
                    enemy_values=[getattr(units[u],"VALUE_REL") for u,p in owners.items() if ps[p].BATTLE_SIDE==1]
                    require(ps[owners[a["target"]]].BATTLE_SIDE==1 and bool(enemy_values),"target side")
                    value=getattr(units[a["target"]],"VALUE_REL")
                    item["attack_target"]={"unit_index_local":a["target"],"value_rel":value,"largest_enemy_value_rel":max(enemy_values),"is_largest_by_value":value==max(enemy_values),"estimated_target_hp_loss_permille":a["defender_self_hp"],"estimated_attacker_hp_loss_permille":a["attacker_self_hp"]}
                if root==i+1:root_action={k:v for k,v in item.items() if k in ("next_action_type","attack_target")}
            series.append(item)
        require(not f.read(1),"extra frame")
    for start,actual in ((rows[1]["players"],series[0]["value"]),(result["players_final"],series[-1]["value"])):
        require([p["ARMY_VALUE_NOW_REL0"] for p in sorted(start,key=lambda p:p["BATTLE_SIDE"])]==actual,"decoded value disagreement")
    stats=summary(series,root)
    if row["completion"]=="terminal":
        require(math.isclose(stats["final_net_loss_pct"][0],row["own_loss_pct"],abs_tol=1e-8) and math.isclose(stats["final_net_loss_pct"][1],row["enemy_loss_pct"],abs_tol=1e-8),"terminal loss disagreement")
    evidence={"schema":1,"trace_fingerprint":row["fingerprint"],"initial_sha256":hashes[0],"final_sha256":hashes[-1],"root_step":root,"root_action":root_action,"series":series,"summary":stats}
    dump(path/"tempo.json",evidence)
    return stats,root_action

def main():
    p=argparse.ArgumentParser();p.add_argument("--batch",type=Path,required=True);a=p.parse_args()
    groups=defaultdict(list);roots=[];n=0
    for lane_path in sorted(a.batch.glob("seed-*/lane.json")):
        lane=json.loads(lane_path.read_text())
        if lane["status"] not in ("PASS","excluded"):continue
        label=lane.get("label") if lane["status"]=="PASS" and lane.get("label",{}).get("complete") is True else None
        root=label["step"] if label else None
        alternatives=[]
        for row in lane["runs"]:
            require(row["status"]=="PASS","invalid audit row")
            job=row["job"]
            group="baseline" if job=="baseline" else "control" if job=="control" else "branch" if job.startswith("a") else job
            stats,action=inspect(lane_path.parent/job/"battle",row,root if group=="branch" else None)
            groups[group].append(stats);n+=1
            if label and group=="branch":
                alternatives.append({"action":row["action"],"policy":row["continuation_policy"],"seed":row["continuation_seed"],"root_action":action,"summary":stats["from_root"],"terminal_net_loss_pct":stats["final_net_loss_pct"],"fingerprint":row["fingerprint"]})
        if label:
            require(len(alternatives)==label["terminal_rollouts"],"tempo label coverage")
            path=lane_path.parent/"dataset"/"tempo-labels.json"
            dump(path,{"schema":1,"state_sha256":label["state_sha256"],"label_sha256":label["label_sha256"],"alternatives":alternatives})
            root_stats=[]
            for act in sorted({v["action"] for v in alternatives}):
                g=[v for v in alternatives if v["action"]==act]
                require(len(g)==4,"tempo action coverage")
                root_stats.append({"action":act,"enemy_mean_pct":statistics.mean(v["terminal_net_loss_pct"][1] for v in g),"own_mean_pct":statistics.mean(v["terminal_net_loss_pct"][0] for v in g)})
            baseline=next(v for v in root_stats if v["action"]==label["baseline_action"])
            best=max(root_stats,key=lambda v:(v["enemy_mean_pct"],-v["own_mean_pct"]))
            roots.append({"id":label["id"],"step":root,"actions":len(root_stats),"baseline":baseline,"best_observed":best,"gain_enemy_pp":best["enemy_mean_pct"]-baseline["enemy_mean_pct"]})
    compact={}
    for group,items in groups.items():
        checkpoints={}
        for k in ("1","3","5","10"):
            v=[x["battle"]["checkpoints"][k]["loss_pct_initial"] for x in items if k in x["battle"]["checkpoints"]]
            checkpoints[k]={"n":len(v),"mean_loss_pct_initial":[statistics.mean(x[i] for x in v) for i in range(2)] if v else None}
        compact[group]={"n":len(items),"first_observed_damage":dict(Counter((x["battle"]["first_observed_damage"] or {}).get("side_receiving","none") for x in items)),"checkpoints":checkpoints,"mean_final_net_loss_pct":[statistics.mean(x["final_net_loss_pct"][i] for x in items) for i in range(2)]}
    dump(a.batch/"tempo-summary.json",{"schema":1,"audited_battles":n,"groups":compact,"roots":roots,"notes":"Indices are our decisions, not all actions; damage in interval is not attribution or exact hit order. VALUE_REL is current rank, not stable stack identity. Best observed is exploratory, not proof."})
    print("TEMPO_AUDIT_PASS",n,flush=True)
if __name__=="__main__":main()
