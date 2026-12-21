"""027C3.1: configure RNG logging structurally in private ML settings."""
import copy
import json
import re

def read_config(text):
    # Preserve quoted strings; VCMI also accepts comments.
    tokens=re.compile(r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*[\s\S]*?\*/')
    clean=tokens.sub(lambda m: m.group(0) if m.group(0).startswith('"') else " ",text)
    obj=json.loads(clean)
    if not isinstance(obj,dict):
        raise ValueError("settings root must be an object")
    return obj

def enable_rng(local,template):
    result=copy.deepcopy(local)
    logging=result.setdefault("logging",{})
    if not isinstance(logging,dict):
        raise ValueError("logging must be an object")
    loggers=logging.get("loggers")
    if loggers is None:
        loggers=copy.deepcopy(template["logging"]["loggers"])
        logging["loggers"]=loggers
    if not isinstance(loggers,list) or any(not isinstance(x,dict) for x in loggers):
        raise ValueError("loggers must be a list of objects")
    found=[x for x in loggers if x.get("domain")=="rng"]
    if len(found)>1:
        raise ValueError("duplicate RNG logger")
    if found:
        found[0]["level"]="trace"
    else:
        loggers.append({"domain":"rng","level":"trace"})
    return result
