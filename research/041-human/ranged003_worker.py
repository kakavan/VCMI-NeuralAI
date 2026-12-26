#!/usr/bin/env python3
"""Restore RANGED002 sealed state, vary attack footprint, optionally force one enemy reply."""
import argparse,json
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged002_worker as R2
from ranged002_state import dump,override
from ranged003_study import legal_rows,alternatives,opportunity
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha

class Search:
    def __init__(self,j,pre,expected):
        self.j=j;self.core=R2.Continuation(j,pre,expected);self.prefix=[]
        self.reply=None;self.window=[];self.forced=False
        self.target=expected['action']['target']
    def choose(self,P,row,hist,z,t,facts,graph,index):
        step=index+1;root=self.j['step'];s=self.j['tactic_side'];plan=self.j.get('response_plan')
        pre=dump(self.core.obj)
        note=self.core.choose(P,row,hist,z,t,facts,graph,index)
        if self.reply is None:
            self.prefix.append(digest(encoded(note)))
            if plan:
                n=len(self.prefix)-1
                need(n<len(plan['prefix_hashes']) and self.prefix[n]==plan['prefix_hashes'][n],
                     'reply prefix changed at '+str(step))
        # Capture first enemy activation regardless of the natural action.
        # Also record actual legal opportunities during eight post-root decisions.
        if step>root and (step<=root+8 or (row['side']!=s and self.reply is None)):
            rows=legal_rows(row,facts,z);o=opportunity(rows,note,self.target)
            o['step']=step
            if row['side']!=s and self.reply is None:
                self.reply=dict(step=step,actor=note['actor'],request_canonical=note['canonical_sha256'],
                    natural_action=note['chosen'],legal_sha256=o['legal_sha256'],legal=rows,
                    alternatives=alternatives(rows,note['chosen']),prefix_hashes=self.prefix[:])
                if plan:
                    need(all(self.reply[k]==plan[k] for k in ('step','actor','request_canonical','natural_action','legal_sha256','prefix_hashes')),
                         'reply observation/menu changed')
                    aid=plan['action']
                    need(aid in {r['action'] for r in self.reply['alternatives']},'reply not predeclared')
                    self.core.obj,changed=override(pre,note,row,facts,z,t,R2.geometry(graph),aid,hist)
                    changed.update(stacks=note['stacks'],state_before=note['state_before'],
                        state_after=digest(encoded(dump(self.core.obj))),canonical_sha256=note['canonical_sha256'],
                        reason='forced_enemy_response',natural_action=note['chosen'])
                    note=changed;self.forced=True
            if step<=root+8:
                o.update(chosen=note['chosen'],action=note['action'])
                self.window.append(o)
        return note

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    pkg=Path(j['package']);src=pkg/'roots/root-0'
    pre=load(src/'root-strategy.json');expected=load(src/'root-options.json')
    need(pre['variant']==j['variant'] and pre['side']==j['tactic_side'] and
         digest(encoded(pre))==expected['state_before'],'strategy memory pin')
    need(j['continuation']=='strategy' and j['action'] in j['allowed_actions'],'spatial branch')
    search=Search(j,pre,expected);W.adapted_cold=R2.adapt(search)
    N.execute(a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=R2.lines(a.out/'tactic-audit.jsonl');records=R2.lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==z['executed'],'trace coverage')
        need(notes[0]['action']['target']==expected['action']['target'] and notes[0]['action']['type']==3,'same target attack')
        forced=[]
        for n,r in zip(notes,records):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'actual action trace')
            if n['side']!=j['tactic_side']:
                if n['reason']=='forced_enemy_response':forced.append(n)
                else:need(n['chosen']==n['baseline'],'unplanned opponent change')
        plan=j.get('response_plan')
        if plan:
            need(search.forced and len(forced)==1 and forced[0]['step']==plan['step'] and forced[0]['chosen']==plan['action'],'forced reply coverage')
        else:need(not search.forced and not forced,'unexpected forced reply')
        q=load(src/'root-request.json')
        evidence=dict(reply=search.reply,window=search.window)
        atomic(a.out/'opportunities.json',encoded(evidence))
        z.update(variant=j['variant'],category=j['category'],tactic_side=j['tactic_side'],continuation='strategy',
            reply_kind=j['reply_kind'],reply_action=plan['action'] if plan else None,
            reply_step=plan['step'] if plan else None,
            opportunities_sha256=sha(a.out/'opportunities.json'),audit_sha256=sha(a.out/'tactic-audit.jsonl'),
            local=R2.local_metrics(notes,j),tactic_metrics=R2.RW.metrics(z,notes,q,j['tactic_side']))
        atomic(path,encoded(z))
    except BaseException as e:
        z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise
if __name__=='__main__':main()
