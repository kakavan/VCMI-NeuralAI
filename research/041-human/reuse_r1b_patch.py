#!/usr/bin/env python3
"""R1B.6: stop the bootstrap before its first native action, after cold terminal proof."""
import argparse
from pathlib import Path
import auto_r1b_multi_patch as M
import auto_r1b_r2_patch as R
from graph_r1b_patch import once,H,C,B
def transform(path,text):
    text=M.transform(path,text)
    if path==R.SERVER:
        text=once(text,'                isolation.close();',r'''                isolation.close();
                if(std::getenv("VCMI_R1B_COLD_ONLY"))
                {
                    const auto marker=dst/"cold-only-complete.txt";
                    auto tmp=marker;tmp+=".tmp";
                    std::ofstream done(tmp);
                    done.exceptions(std::ios::failbit | std::ios::badbit);
                    done<<"R1B_COLD_ONLY_COMPLETE bootstrap_actions=0\n";
                    done.close();
                    std::filesystem::rename(tmp,marker);
                    // Explicit probe-only process termination. The parent drains its private group.
                    std::_Exit(0);
                }''')
    return text
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    paths=[H,C,R.HEADER,B,R.SERVER]
    result={name:transform(name,(a.stage/name).read_text()) for name in paths}
    for name,s in result.items():(a.stage/name).write_text(s)
if __name__=='__main__':main()
