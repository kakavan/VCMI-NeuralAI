#!/usr/bin/env python3
"""Native wheel undo pilot using the existing R2 history and guarded replay."""
import argparse
import os
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from trainer048 import App,prefix,events,encoded,digest,atomic,need,stop_group
import json

class WheelApp(App):
    def __init__(self,a):
        self.wheel_offset=0;self.armed_token=None
        super().__init__(a)
        self.window.title('VCMI Universal Trainer 048 R3')
        self.wheel_enabled=tk.BooleanVar(value=True)
        ttk.Checkbutton(self.window,text='Колёсико назад — отменить последний свой ход',variable=self.wheel_enabled).pack(anchor='w',padx=12,pady=4)
        start=self.T.start
        def wheel_start(*args,**kwargs):
            old=os.environ.get('VCMI_TRAINER048_WHEEL')
            try:
                os.environ['VCMI_TRAINER048_WHEEL']=str(self.run)
                return start(*args,**kwargs)
            finally:
                if old is None:os.environ.pop('VCMI_TRAINER048_WHEEL',None)
                else:os.environ['VCMI_TRAINER048_WHEEL']=old
        self.T.start=wheel_start
    def disarm(self):
        if self.run is not None:(self.run/'wheel-armed').unlink(missing_ok=True)
        self.armed_token=None
    def launch(self,branch,parent):
        self.disarm()
        self.wheel_offset=0
        super().launch(branch,parent)
    def finish(self):
        self.disarm()
        super().finish()
    def stop(self):
        self.disarm()
        super().stop()
    def fail(self,e):
        self.disarm()
        super().fail(e)
    def tick(self):
        try:
            if self.proc is not None:
                self.poll()
                if self.proc is not None:self.wheel_tick()
        except Exception as e:self.fail(e)
        self.refresh_buttons();self.window.after(40,self.tick)
    def wheel_tick(self):
        ready=self.wheel_enabled.get() and not self.gate and self.at_prompt() and len(self.index)>1
        token=digest(encoded(self.obs)) if ready else None
        f=self.run/'wheel-request';requests=[]
        if f.is_file():
            with f.open('rb') as stream:
                stream.seek(self.wheel_offset);raw=stream.read()
            n=raw.rfind(b'\n')+1
            if n:
                self.wheel_offset+=n
                requests=raw[:n].splitlines()
        if token is not None and token==self.armed_token and token.encode() in requests:
            self.disarm()
            self.wheel_back()
            return
        if token!=self.armed_token:
            self.disarm()
            if token is not None:
                atomic(self.run/'wheel-armed',(token+'\n').encode());self.armed_token=token
    def wheel_back(self):
        # Coalesce wheel bursts, require the same human prompt, keep the parent.
        if self.proc is None or self.gate or not self.at_prompt() or len(self.index)<2:return
        obs=events((self.bp/'actions.txt').read_bytes())
        if obs!=self.obs:return
        log=self.bridge/'decisions.jsonl'
        decisions=[json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
        b=prefix(obs,self.index[-2][0],decisions)
        b['proof']=(self.bp/'castle-initial.txt').read_bytes()
        if events((self.bp/'actions.txt').read_bytes())!=obs:return
        parent=self.run
        atomic(parent/'branch-status.json',encoded(dict(status='SUPERSEDED_BY_REWIND',target_step=b['step'],training_labels=0)))
        print('TRAINER048_WHEEL_BACK',parent,b['step'],flush=True)
        stop_group(self.proc);self.proc=None
        self.launch(b,parent)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','bin','remote'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--manifest',type=Path);p.add_argument('--history',type=Path);a=p.parse_args()
    need(a.bin.is_file(),'trainer048 wheel client missing')
    WheelApp(a).mainloop()
if __name__=='__main__':main()
