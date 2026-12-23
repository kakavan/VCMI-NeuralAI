#!/usr/bin/env python3
"""Universal Trainer 048 pilot: ordinary native VCMI and guarded restart/rewind."""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
import time
import tkinter as tk
from tkinter import ttk,messagebox,filedialog

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'041-human'))
from import_human041 import atomic,digest,encoded,need,parse_actions,inspect,read_archive
from native_replay042 import events,check_prefix,human_moves,ProcessAPI,stop_group

SCENARIO='castle-mirror-B13'
KNOWN='0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd'
TYPES={5:'Движение',6:'Ожидание',7:'Защита',8:'Атака',9:'Выстрел'}

def prompts(obs):
    step=0;out=[]
    for i,line in enumerate(obs):
        if line.startswith('ACTION '):step+=1
        if line.startswith('PROMPT '):out.append((i,step+1,int(line.split()[1])))
    return out

def prefix(obs,idx,decisions):
    need(0<=idx<len(obs) and obs[idx].startswith('PROMPT '),'rewind target must be human prompt')
    expected=obs[:idx+1]
    count=sum(l.startswith('ACTION ') for l in expected)
    prior=parse_actions(('\n'.join(expected[:-1])+'\n').encode()) if count else []
    need(len(prior)==count,'prefix action count')
    ai=[x for x in prior if x['side']==1]
    need(len(decisions)>=len(ai),'missing AI prefix decisions')
    refs=decisions[:len(ai)]
    for n,(x,y) in enumerate(zip(ai,refs),1):
        need(y['serial']==n and y['history']==x['step']-1 and y['actor']==f"1:{x['actor']%7}",'prefix AI identity')
    moves=human_moves(dict(steps=prior)) if any(x['side']==0 for x in prior) else b''
    return dict(expected=expected,refs=refs,moves=moves,step=count+1,actor=int(obs[idx].split()[1]))

def load_package(root,path):
    # Trusted local adapter only, never execute Python from a model package.
    if path is None:
        w=root/'models/CASTLE/G0031-B/weights.json'
        return dict(schema=1,id='G0031 B',adapter='castle-native039-v1',scenario=SCENARIO,sha256=KNOWN,weights=str(w)),w
    m=json.loads(path.read_text())
    need(set(m)=={'schema','id','adapter','scenario','sha256','weights'} and m['schema']==1 and m['adapter']=='castle-native039-v1' and m['scenario']==SCENARIO,'unsupported model manifest')
    need(isinstance(m['id'],str) and m['id'].strip() and re.fullmatch('[a-f0-9]{64}',m['sha256']) is not None,'model identity')
    w=(path.parent/m['weights']).resolve()
    need(w.is_relative_to(path.parent.resolve()),'model weights must be in package')
    return m,w

def saved_history(root,archive):
    archive=archive.resolve()
    name=re.fullmatch(r'castle-native039-trainer048-(\d{8}-\d{6}-[a-f0-9]+)\.tar\.gz',archive.name)
    need(name is not None,'выберите архив Universal Trainer 048')
    summary,rows=inspect(archive);files=read_archive(archive)
    run=root/'universal-trainer048'/name[1]
    need(run.is_dir() and not run.is_symlink(),'исходная локальная ветка не найдена')
    meta=json.loads(files['branch.json']);report=json.loads(files['report.json'])
    need(meta['schema']==1 and meta['scenario']==SCENARIO and meta==report['trainer048'],'branch identity')
    m=meta['model'];sha=summary['model_sha256']
    need(m['schema']==1 and m['adapter']=='castle-native039-v1' and m['scenario']==SCENARIO and m['sha256']==meta['model_sha256']==sha,'saved model identity')
    weight=run/'weights.json'
    need(weight.is_file() and digest(weight.read_bytes())==sha,'saved model weights mismatch')
    for path in ('branch.json','report.json','battle/actions.txt','battle/castle-initial.txt','bridge/decisions.jsonl'):
        need((run/path).read_bytes()==files[path],'local history differs from archive: '+path)
    obs=events(files['battle/actions.txt'])
    need(len(prompts(obs))==summary['human_positions'],'saved human history coverage')
    return dict(run=run,archive=archive,meta=meta,manifest=m,weight=weight,sha=sha,obs=obs,summary=summary,serial=summary['ai_positions']+1)

class App:
    def __init__(self,a):
        self.root=a.root.resolve();self.bin=a.bin.resolve();self.remote=a.remote.resolve()
        self.td=self.root/'trainer021'
        spec=importlib.util.spec_from_file_location('trainer021_original',self.td/'trainer.py')
        self.T=importlib.util.module_from_spec(spec);sys.path.insert(0,str(self.td));spec.loader.exec_module(self.T);self.T.sp=ProcessAPI()
        self.T.check(self.td/'cases/B13')
        sys.path.insert(0,str(self.root/'programs/vcmi-native039-docs/research/039-native'))
        import play_native039 as P
        self.P=P
        self.base=self.root/'universal-trainer048';self.base.mkdir(exist_ok=True)
        self.lock=(self.base/'ui.lock').open('a');fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.window=tk.Tk();self.window.title('VCMI Universal Trainer 048');self.window.geometry('560x790');self.window.minsize(480,600)
        self.proc=None;self.run=None;self.branch=None;self.obs=[];self.index=[];self.serial=1;self.archive=None;self.gate=False
        self.package=None;self.model=None;self.manifest=None;self.wsha=None
        self.status=tk.StringVar(value='Выберите модель и начните бой')
        self.modelname=tk.StringVar()
        self.session=tk.StringVar(value='Новая сессия')
        frame=ttk.Frame(self.window,padding=12);frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='VCMI Universal Trainer',font=('Sans',17,'bold')).pack(anchor='w')
        ttk.Label(frame,text='Замок · зеркало 100/70/50/30/20/10/5 · B13',wraplength=490).pack(anchor='w',pady=6)
        ttk.Label(frame,textvariable=self.modelname).pack(anchor='w')
        self.modelbtn=ttk.Button(frame,text='Загрузить manifest модели…',command=self.pick_model);self.modelbtn.pack(fill='x',pady=4)
        self.startbtn=ttk.Button(frame,text='Новый бой',command=self.new);self.startbtn.pack(fill='x',pady=4)
        self.historybtn=ttk.Button(frame,text='Открыть сохранённый бой…',command=self.pick_history);self.historybtn.pack(fill='x',pady=4)
        ttk.Label(frame,textvariable=self.session,wraplength=490).pack(anchor='w',pady=4)
        ttk.Label(frame,text='История твоих ходов (выбери ход для возврата)').pack(anchor='w')
        history=ttk.Frame(frame);history.pack(fill='both',expand=True,pady=6)
        scroll=ttk.Scrollbar(history,orient='vertical')
        self.list=tk.Listbox(history,height=16,exportselection=False,yscrollcommand=scroll.set)
        scroll.configure(command=self.list.yview);scroll.pack(side='right',fill='y')
        self.list.pack(side='left',fill='both',expand=True)
        self.back=ttk.Button(frame,text='↶ Отменить последний свой ход',command=lambda:self.rewind(True));self.back.pack(fill='x',pady=3)
        self.choosebtn=ttk.Button(frame,text='↶ Вернуться перед выбранным ходом',command=lambda:self.rewind(False));self.choosebtn.pack(fill='x',pady=3)
        self.stopbtn=ttk.Button(frame,text='Остановить бой (сохранить журнал)',command=self.stop);self.stopbtn.pack(fill='x',pady=3)
        self.sendbtn=ttk.Button(frame,text='Отправить завершённую ветку на сервер',command=self.send);self.sendbtn.pack(fill='x',pady=3)
        ttk.Label(frame,textvariable=self.status,wraplength=490).pack(anchor='w',pady=8)
        self.window.protocol('WM_DELETE_WINDOW',self.close)
        self.set_model(a.manifest)
        if a.history:self.open_history(a.history)
        self.refresh_buttons()
        self.window.after(40,self.tick)
    def set_model(self,path):
        m,w=load_package(self.root,path);need(w.is_file() and digest(w.read_bytes())==m['sha256'],'model hash mismatch')
        model=self.P.load(w);need(model['MOVE'][0].shape[0]==901,'unsupported feature width')
        self.manifest=m;self.weight=w;self.model=model;self.wsha=m['sha256'];self.modelname.set('Модель: '+m['id'])
    def pick_model(self):
        path=filedialog.askopenfilename(filetypes=[('Model manifest','*.json')])
        if path:
            try:
                self.set_model(Path(path).resolve())
                # A new model selection must never silently change a saved branch's replay.
                self.archive=None;self.run=None;self.obs=[];self.index=[];self.branch=None;self.gate=False
                self.list.delete(0,'end');self.session.set('Новая сессия')
                self.status.set('Модель выбрана. Начните новый бой или откройте историю.')
            except Exception as e:messagebox.showerror('Модель',str(e))
    def pick_history(self):
        if self.proc is not None:return
        path=filedialog.askopenfilename(initialdir=self.root/'archives',title='Открыть сохранённую партию',filetypes=[('Trainer048','castle-native039-trainer048-*.tar.gz'),('Архивы','*.tar.gz')])
        if path:
            try:self.open_history(Path(path))
            except Exception as e:messagebox.showerror('История партии',str(e))
    def open_history(self,path):
        need(self.proc is None,'сначала завершите текущую игру')
        saved=saved_history(self.root,path)
        model=self.P.load(saved['weight']);need(model['MOVE'][0].shape[0]==901,'unsupported feature width')
        self.run=saved['run'];self.bp=self.run/'battle';self.bridge=self.run/'bridge'
        self.archive=saved['archive'];self.branch=None;self.gate=False;self.serial=saved['serial']
        self.meta=saved['meta'];self.manifest=saved['manifest'];self.weight=saved['weight'];self.wsha=saved['sha'];self.model=model
        self.modelname.set('Модель: '+self.manifest['id'])
        self.obs=[];self.index=[];self.list.delete(0,'end')
        self.update_history(saved['obs'])
        self.session.set('Сохранённая ветка: '+self.run.name)
        summary=saved['summary'];outcome='Победа' if summary['winner_recorded']==0 else 'Поражение'
        self.status.set(f"{outcome}. {summary['positions']} решений. Выберите ход для возврата.")
        self.refresh_buttons()
        print('TRAINER048_HISTORY_OPEN',self.archive,summary['positions'],flush=True)
    def refresh_buttons(self):
        active=self.proc is not None
        self.startbtn.configure(state='disabled' if active else 'normal')
        self.modelbtn.configure(state='disabled' if active else 'normal')
        self.historybtn.configure(state='disabled' if active else 'normal')
        ready=bool((active and self.at_prompt() and not self.gate) or (not active and self.archive))
        available=len(self.index)-(1 if active else 0)
        self.back.configure(state='normal' if ready and available>0 else 'disabled')
        self.choosebtn.configure(state='normal' if ready and available>0 else 'disabled')
        self.stopbtn.configure(state='normal' if active else 'disabled')
        self.sendbtn.configure(state='normal' if self.archive else 'disabled')
    def at_prompt(self):
        # Only allow rewind while awaiting a human action (never mid-animation).
        return bool(self.obs and self.index and self.index[-1][1]==sum(x.startswith('ACTION ') for x in self.obs)+1 and self.obs[-1].startswith('PROMPT '))
    def new(self):
        try:self.launch(None,None)
        except Exception as e:self.fail(e)
    def launch(self,branch,parent):
        self.run=self.base/self.T.stamp();self.run.mkdir(mode=0o700)
        self.bridge=self.run/'bridge';self.bridge.mkdir();self.bp=self.run/'battle'
        self.archive=None;self.branch=branch;self.gate=branch is not None;self.serial=1;self.obs=[];self.index=[]
        self.list.delete(0,'end')
        shutil.copy2(self.weight,self.run/'weights.json')
        need(digest((self.run/'weights.json').read_bytes())==self.wsha,'copied model identity')
        self.model=self.P.load(self.run/'weights.json')
        self.meta=dict(schema=1,scenario=SCENARIO,model=self.manifest,model_sha256=self.wsha,parent=str(parent) if parent else None,rewind_before_step=branch['step'] if branch else None,training_labels=0,full_state_verified=False)
        atomic(self.run/'branch.json',encoded(self.meta))
        launch=self.run/'bin';launch.mkdir()
        for x in self.bin.parent.iterdir():
            if x.name!='vcmiclient':(launch/x.name).symlink_to(x)
        (launch/'vcmiclient').symlink_to(self.bin)
        old={k:os.environ.get(k) for k in ('VCMI_CASTLE_NATIVE','VCMI_REPLAY042_HUMAN','VCMI_TRAINER048_GATE','VCMI_CASTLE_DUAL')}
        try:
            os.environ['VCMI_CASTLE_NATIVE']=str(self.bridge)
            os.environ.pop('VCMI_CASTLE_DUAL',None)
            if branch:
                atomic(self.run/'human-moves.txt',branch['moves'])
                os.environ['VCMI_REPLAY042_HUMAN']=str(self.run/'human-moves.txt')
                os.environ['VCMI_TRAINER048_GATE']=str(self.run/'release')
            else:
                os.environ.pop('VCMI_REPLAY042_HUMAN',None);os.environ.pop('VCMI_TRAINER048_GATE',None)
            self.proc=self.T.start('B13','MMAI',self.bp,cases=self.td/'cases',b=launch)
        finally:
            for k,v in old.items():
                if v is None:os.environ.pop(k,None)
                else:os.environ[k]=v
        self.session.set('Ветка: '+self.run.name)
        self.status.set('Восстанавливаем позицию…' if branch else 'Игра запущена')
        self.started=time.monotonic()
    def rewind(self,last):
        active=self.proc is not None
        if self.gate or (active and not self.at_prompt()) or (not active and not self.archive):return
        available=len(self.index)-(1 if active else 0)
        sel=self.list.curselection()
        i=available-1 if last else (sel[0] if sel else -1)
        if not 0<=i<available:return
        try:
            obs=events((self.bp/'actions.txt').read_bytes())
            need(obs==self.obs,'ход уже изменился; выберите снова')
            log=self.bridge/'decisions.jsonl'
            decisions=[json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
            b=prefix(obs,self.index[i][0],decisions)
            b['proof']=(self.bp/'castle-initial.txt').read_bytes()
            if not messagebox.askyesno('Перемотка',f"Вернуться перед ходом {b['step']}? Текущая ветка останется на диске."):return
            # Recheck after the confirmation dialog, before stopping the parent.
            need(events((self.bp/'actions.txt').read_bytes())==obs,'ход изменился; попробуйте снова')
            parent=self.run
            if active:atomic(parent/'branch-status.json',encoded(dict(status='SUPERSEDED_BY_REWIND',target_step=b['step'],training_labels=0)))
            if self.proc is not None:stop_group(self.proc);self.proc=None
            self.launch(b,parent)
        except Exception as e:
            # A stale UI selection is not a reason to kill a live game.
            if self.proc is not None:
                self.status.set('Возврат отменён: '+str(e))
                messagebox.showwarning('Перемотка',str(e))
            else:self.fail(e)
    def tick(self):
        try:
            if self.proc is not None:self.poll()
        except Exception as e:self.fail(e)
        self.refresh_buttons();self.window.after(40,self.tick)
    def poll(self):
        p=self.bp/'actions.txt';raw=p.read_bytes() if p.exists() else b''
        obs=events(raw)
        if self.gate:
            check_prefix(self.branch['expected'],obs)
            if obs==self.branch['expected'] and self.serial==len(self.branch['refs'])+1:
                need((self.bp/'castle-initial.txt').read_bytes()==self.branch['proof'],'initial state mismatch')
                atomic(self.run/'release',b'GO\n');self.gate=False
                self.meta['handoff_observations_match']=True
                atomic(self.run/'branch.json',encoded(self.meta))
                self.status.set('Позиция восстановлена — теперь твой ход')
                print('TRAINER048_HANDOFF',self.run,self.branch['step'],flush=True)
            else:need(time.monotonic()-self.started<180,'rewind timeout')
        req=self.bridge/f'request-{self.serial}.json'
        if req.is_file():
            payload=req.read_bytes();q=json.loads(payload)
            raw=p.read_bytes()
            obs=events(raw)
            if self.gate:check_prefix(self.branch['expected'],obs)
            need(q['serial']==self.serial,'request serial')
            proof=self.bp/'castle-initial.txt'
            need(proof.is_file() and [list(map(int,l.split()))[:2] for l in proof.read_text().splitlines()]==[[i,n] for i,n in enumerate(self.P.QTY)],'initial proof')
            aid,ev=self.P.select(q,(self.bridge/f'render-{self.serial}.txt').read_text(),raw.decode(),self.model)
            ev['request_sha256']=digest(payload)
            if self.gate:
                need(self.serial<=len(self.branch['refs']),'unexpected AI before handoff')
                ref=self.branch['refs'][self.serial-1]
                need(ev==ref,'rewind AI decision/request mismatch')
            with (self.bridge/'decisions.jsonl').open('a') as f:f.write(json.dumps(ev,ensure_ascii=False)+'\n')
            atomic(self.bridge/f'reply-{self.serial}.txt',(str(aid)+'\n').encode())
            self.serial+=1
        self.update_history(obs)
        if self.proc.poll() is not None:self.finish()
    def update_history(self,obs):
        if obs!=self.obs:
            self.obs=obs;new=prompts(obs)
            # Update list without stealing the selected entry when nothing changed.
            if new!=self.index:
                self.index=new;self.list.delete(0,'end')
                for i,step,actor in new:
                    line=next((x for x in obs[i+1:] if x.startswith('ACTION ')),None)
                    m=re.search(r"actionType '(\d+)'",line or '')
                    label=TYPES.get(int(m[1]),'?') if m else 'Твой ход'
                    self.list.insert('end',f'{step:3d} · стек {actor%7+1} · {label}')
                self.list.see('end')
    def finish(self):
        rc=self.proc.returncode;stop_group(self.proc);self.proc=None
        need(not self.gate,'client exited before rewind handoff')
        raw=(self.bp/'actions.txt').read_bytes();console=(self.bp/'console.log').read_text(errors='replace')
        self.update_history(events(raw))
        result=self.bp/'B13.result'
        report=dict(status='NATIVE_EXPERIMENT_COMPLETE',candidate=self.manifest['id'],model_sha256=self.wsha,source_case='B13',experimental=True,training=False,engine='5f7a0bc-native',exit_code=rc,model_decisions=self.serial-1,initial_proof=(self.bp/'castle-initial.txt').is_file(),result_present=result.is_file(),manual=b'PROMPT ' in raw and b'\nAUTO\n' not in b'\n'+raw+b'\n',fallback=bool(re.search(r'falling back to BattleAI|fallback to BattleAI|CASTLE_NATIVE_FAILED',console,re.I)),model_unchanged=digest((self.run/'weights.json').read_bytes())==self.wsha,trainer048=self.meta)
        if not report['result_present']:
            report['status']='UNFINISHED_EXIT';report['training']=False
            atomic(self.run/'report.json',encoded(report))
            atomic(self.run/'branch-status.json',encoded(dict(status='UNFINISHED_EXIT',exit_code=rc,training_labels=0)))
            self.status.set('Бой закрыт без результата. Журнал сохранён. Откройте прежний завершённый бой.')
            print('TRAINER048_UNFINISHED_EXIT',self.run,rc,flush=True)
            return
        need(rc==0 and report['model_decisions']>0 and not report['fallback'],'incomplete battle')
        atomic(self.run/'report.json',encoded(report))
        archives=self.root/'archives';archives.mkdir(exist_ok=True)
        final=archives/f'castle-native039-trainer048-{self.run.name}.tar.gz';temp=final.with_suffix('.partial')
        with tarfile.open(temp,'w:gz') as tar:
            for name in ('report.json','branch.json','bridge'):tar.add(self.run/name,arcname=name)
            for x in self.bp.iterdir():
                if x.is_file() and not x.is_symlink():tar.add(x,arcname='battle/'+x.name)
        summary,_=inspect(temp)
        need(not final.exists(),'archive already exists')
        temp.rename(final);self.archive=final
        outcome='Победа' if summary['winner_recorded']==0 else 'Поражение'
        self.status.set(f"{outcome}. {summary['positions']} решений. Можно вернуться к ходу или отправить архив.")
        print('TRAINER048_ARCHIVE',final,digest(final.read_bytes()),flush=True)
    def send(self):
        if not self.archive:return
        try:
            dest=self.remote/'archives'
            need(dest.is_dir(),'серверная папка недоступна')
            path=dest/self.archive.name;sha=digest(self.archive.read_bytes())
            if path.exists():need(digest(path.read_bytes())==sha,'archive name conflict')
            else:
                tmp=dest/('.'+path.name+'.'+str(os.getpid())+'.partial')
                shutil.copy2(self.archive,tmp);need(digest(tmp.read_bytes())==sha,'transfer hash mismatch')
                need(not path.exists(),'archive name conflict');tmp.rename(path)
            self.status.set('Архив отправлен; SHA256 совпал. Импорт отдельно.')
        except Exception as e:messagebox.showerror('Отправка',str(e))
    def stop(self):
        if self.proc is not None:
            stop_group(self.proc);self.proc=None
            atomic(self.run/'branch-status.json',encoded(dict(status='USER_STOP',training_labels=0)))
        self.status.set('Бой остановлен; журнал сохранён локально')
    def fail(self,e):
        if self.proc is not None:
            stop_group(self.proc);self.proc=None
        if self.run:atomic(self.run/'branch-status.json',encoded(dict(status='FAILED',error=repr(e),training_labels=0)))
        self.status.set('Ошибка: '+str(e));print('TRAINER048_FAILED',repr(e),flush=True)
        messagebox.showerror('Тренажёр',str(e))
    def close(self):
        if self.proc is not None:self.stop()
        self.window.destroy()
    def mainloop(self):self.window.mainloop()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','bin','remote'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--manifest',type=Path);p.add_argument('--history',type=Path);a=p.parse_args()
    need(a.bin.is_file(),'trainer048 client missing')
    App(a).mainloop()
if __name__=='__main__':main()
