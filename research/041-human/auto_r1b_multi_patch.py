#!/usr/bin/env python3
"""R1B.5: generalize the verified R2 generator to a selected approved root."""
from pathlib import Path
import argparse
import auto_r1b_r2_patch as R
from graph_r1b_patch import once,H,C,B

def transform(path,text):
    text=R.transform(path,text)
    if path==R.SERVER:
        text=once(text,'for(int id:{48})',r'''const auto * selectedRoot=std::getenv("VCMI_R1B_COLD_ROOT");
            if(!selectedRoot)throw std::runtime_error("R1B root selection missing");
            const int rootId=std::stoi(selectedRoot);
            if(rootId!=0 && rootId!=7 && rootId!=24 && rootId!=39 && rootId!=48)
                throw std::runtime_error("R1B unapproved root");
            for(int id:{rootId})''')
    return text

def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    paths=[H,C,R.HEADER,B,R.SERVER]
    result={name:transform(name,(a.stage/name).read_text()) for name in paths}
    for name,s in result.items():(a.stage/name).write_text(s)
if __name__=='__main__':main()
