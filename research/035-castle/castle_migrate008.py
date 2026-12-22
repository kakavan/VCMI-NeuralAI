"""Copy last committed 007 A/B pair, preserving exact feature schema."""
import fcntl
import json
import shutil
from castle_night004 import dump
from castle_team007 import digest,require

SOURCE_COMMIT="72005a13f65af05036948a5821220a3ea995d843"

def migrate(source,state,commit):
    require(source.is_dir() and (source/"STOP").exists(),"stop SELFPLAY007 first")
    with (source/"night.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        meta=json.loads((source/"latest.json").read_text())
        require(meta["task_commit"]==SOURCE_COMMIT and set(meta["teams"])=={"A","B"},"007 checkpoint source")
        require(meta["generation"]>=2,"007 battle batch has not yet produced a trained generation")
        target=state/"imported007";target.mkdir(exist_ok=True)
        for team,v in meta["teams"].items():
            td=target/team;td.mkdir(exist_ok=True)
            for key in ("model","corpus"):
                old=(source/v[key]).resolve()
                require(old.is_relative_to(source.resolve()) and old.is_file() and digest(old)==v[key+"_sha256"],"007 hash")
                new=td/old.name
                if not new.exists():shutil.copy2(old,new)
                require(digest(new)==v[key+"_sha256"],"copied hash")
                v[key]=str(new.relative_to(state))
            dump(td/"training.json",v)
        meta["source_task_commit"]=SOURCE_COMMIT
        meta["task_commit"]=commit
        dump(state/"latest.json",meta)
        print("CASTLE_IMPORTED_007",meta["generation"],flush=True)
