#!/usr/bin/env python3
"""Record pre-action damage inputs while playing the UNCHANGED native policy."""
import argparse,sys
from pathlib import Path
import night056_worker as NW
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
from fizmig057_damage import prediction,evaluate,summarize
import fizmig058_sequence as Q
import fizmig059_queue as T
import fizmig060_reach as G
class Study(NW.Study):
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        n=super().choose(P,row,hist,z,t,facts,graph,index,payload,text,serial,slot)
        if self.capture:
            c=dict(step=index+1,side=row['side'],round=row['round'],serial=serial,actor=facts['actor'],chosen=n['chosen'],
                   action=n['action'],stack_columns=facts['stack_columns'],stacks=facts['stacks'],request_sha256=digest(payload),render_sha256=digest(text.encode()),render=text)
            c['prediction']=prediction(c)
            c['sequence_prediction']=Q.predict(c)
            c['queue_prediction']=T.predict(c)
            c['adjacency']=sorted([list(e) for e in zip(*graph['edges']["('Hex', 'Adjacent', 'Hex')"]['index'])])
            c['legal_menu']=[dict(id=k,**facts['actions'][str(k)]) for k in row['legal_ids']]
            c['reach_prediction']=G.predict(c,c['adjacency'])
            with (slot/'damage-inputs.jsonl').open('ab') as af:af.write(encoded(c)+b'\n')
        return n
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    NW.Study=Study
    NW.main()
    path=a.out/'result.json';z=load(path)
    try:
        from ranged002_worker import lines
        caps=lines(a.out/'damage-inputs.jsonl');records=lines(a.out/'cold-decisions.jsonl')
        need(len(caps)==len(records)==z['executed'] and z['step']==1,'complete initial-root trace')
        for c,r in zip(caps,records):
            need(all(c[k]==r[k] for k in ('step','side','round','serial','actor','chosen','action','request_sha256')),'prediction/actual trace linkage')
            need(digest(c['render'].encode())==c['render_sha256'],'render source digest')
        native=a.out/'proof/root-0/suffix-actions.txt'
        rows=evaluate(caps,native.read_text())
        atomic(a.out/'damage-checks.json',encoded(rows))
        z.update(damage=summarize(rows),damage_inputs_sha256=sha(a.out/'damage-inputs.jsonl'),
                 damage_checks_sha256=sha(a.out/'damage-checks.json'),native_log_sha256=sha(native))
        sr=Q.evaluate(caps,native.read_text())
        atomic(a.out/'sequence-checks.json',encoded(sr))
        z.update(sequence=Q.summary(sr),sequence_checks_sha256=sha(a.out/'sequence-checks.json'))
        qr=T.evaluate(caps)
        atomic(a.out/'queue-checks.json',encoded(qr))
        z.update(queue=T.summary(qr),queue_checks_sha256=sha(a.out/'queue-checks.json'))
        gr=[G.compare(c) for c in caps]
        atomic(a.out/'reach-checks.json',encoded(gr))
        z.update(reach=G.summary(gr),reach_checks_sha256=sha(a.out/'reach-checks.json'))
        # A mechanical hypothesis mismatch is data, not a worker crash.
        atomic(path,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise
if __name__=='__main__':main()
