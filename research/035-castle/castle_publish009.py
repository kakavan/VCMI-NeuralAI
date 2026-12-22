"""Publish immutable compact reports; never upload model weights or raw graphs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

BRANCH = 'research-results'
PREFIX = 'research/castle/selfplay008'


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_text())


def delta(outcome, control):
    own, enemy = outcome['terminal_loss_pct']
    co, ce = control['terminal_loss_pct']
    de, do = round(enemy-ce, 8), round(own-co, 8)
    return {'enemy_gain_pp':de,'own_loss_change_pp':do,
            'verdict':'better' if de>0 or (de==0 and do<0) else 'worse' if de<0 or (de==0 and do>0) else 'equal'}


def comparisons(report):
    q=report['qwen']; result=[]
    for plan in q['plans']:
        matches=[r for r in report['roots'] if r['seed']==plan['seed'] and r['turn']==plan['turn']]
        require(len(matches)==1,'Qwen root join')
        r=matches[0]; a=plan['action']; side=r['side']
        require(r['root_sha256']==plan['root_sha256'] and r['policies'][side]==plan['team'],'Qwen identity')
        item={'plan':plan,'status':'excluded_lane'}
        if r['seed'] in report['accepted_seeds']:
            require(r['complete'] and a in r.get('qwen_actions',[]),'Qwen accepted action missing')
            outcomes={o['action']:o for o in r['outcomes']}
            require(len(outcomes)==len(r['outcomes']) and a in outcomes,'Qwen outcome join')
            base=outcomes[r['baseline_action']]; chosen=outcomes[a]
            prior=[o for k,o in outcomes.items() if k not in r['qwen_actions']]
            best=max(prior,key=lambda o:(o['terminal_loss_pct'][1],-o['terminal_loss_pct'][0],-o['action']))
            item.update(status='verified_training_example',baseline=base,previous_best=best,qwen_outcome=chosen,
                        versus_baseline=delta(chosen,base),versus_previous_best=delta(chosen,best))
        result.append(item)
    require(sum(x['status']=='verified_training_example' for x in result)==sum(len(r.get('qwen_actions',[])) for r in report['roots'] if r['seed'] in report['accepted_seeds']),'Qwen coverage')
    return result


def make_report(summary, entry, report, source_sha):
    require(entry['status']=='TRAINED' and report['task_commit']==summary['task_commit'],'completed cycle identity')
    require(report['model_sha256']==entry['model_sha256'] and report['accepted_seeds']==entry['accepted_seeds'],'cycle provenance')
    gen=[g for g in summary['generations'] if g['generation']==entry['next_generation']]
    require(len(gen)==1 and {t:v['model_sha256'] for t,v in gen[0]['teams'].items()}==entry['next_model_sha256'],'generation join')
    evidence=comparisons(report)
    require(sum(x['status']=='verified_training_example' for x in evidence)==entry['qwen']['verified_actions'],'training count')
    metrics={t:{k:v[k] for k in ('examples','unique_graphs','model_sha256','corpus_sha256','metrics')} for t,v in gen[0]['teams'].items()}
    return {'schema':1,'experiment':'CASTLE-AB-QWEN','session':summary['session'],'task_commit':summary['task_commit'],
            'first_seed':entry['first_seed'],'source_report_sha256':source_sha,'archive_sha256':entry['sha256'],
            'generation_before':entry['generation'],'generation_after':entry['next_generation'],
            'model_sha256_before':entry['model_sha256'],'training':metrics,'accepted_seeds':entry['accepted_seeds'],
            'excluded_seeds':entry['excluded_seeds'],'counts':{k:entry[k] for k in ('battles','decisions','roots','actions','new_examples')},
            'competition':entry['competition'],'analysis':entry['analysis'],'qwen':report['qwen'],'qwen_evidence':evidence,
            'interpretation':'Same seed and frozen continuation. No matched random-selection control or independent strength test. Training inclusion does not prove learning benefit.'}


def git(repo,*args,env=None,input=None):
    return subprocess.run(['git','-C',str(repo),*args],input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=120,env=env).stdout


def publish(repo, path, raw):
    require(path.startswith(PREFIX+'/') and '..' not in Path(path).parts,'report path')
    git(repo,'fetch','--no-tags','origin',f'refs/heads/{BRANCH}')
    base=git(repo,'rev-parse','FETCH_HEAD').decode().strip()
    exists=git(repo,'ls-tree',base,'--',path)
    if exists:
        require(git(repo,'show',f'{base}:{path}')==raw,'immutable report conflict')
        return base
    with tempfile.TemporaryDirectory(prefix='castle-git-index-') as tmp:
        env=dict(os.environ,GIT_INDEX_FILE=str(Path(tmp)/'index'))
        git(repo,'read-tree',base,env=env)
        blob=git(repo,'hash-object','-w','--stdin',input=raw).decode().strip()
        git(repo,'update-index','--add','--cacheinfo',f'100644,{blob},{path}',env=env)
        tree=git(repo,'write-tree',env=env).decode().strip()
        commit=git(repo,'commit-tree',tree,'-p',base,'-m',f'Castle Qwen cycle {Path(path).parent.name}').decode().strip()
        git(repo,'push','origin',f'{commit}:refs/heads/{BRANCH}')
    git(repo,'fetch','--no-tags','origin',f'refs/heads/{BRANCH}')
    remote=git(repo,'rev-parse','FETCH_HEAD').decode().strip()
    require(git(repo,'show',f'{remote}:{path}')==raw,'remote readback mismatch')
    return commit


def publish_pending(state, repo):
    receipts=state/'github-published009';receipts.mkdir(exist_ok=True)
    for p in sorted(state.glob('*/summary.json')):
        summary=read(p)
        for entry in summary['batches']:
            if entry['status']!='TRAINED':continue
            seed=entry['first_seed']; receipt=receipts/f'{seed}.json'
            if receipt.exists():continue
            batch=Path(entry['batch']);source=batch/'report.json'; raw=source.read_bytes()
            report=make_report(summary,entry,json.loads(raw),digest(raw))
            content=(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
            path=f'{PREFIX}/{seed}/report.json'
            commit=publish(repo,path,content)
            tmp=receipt.with_suffix('.tmp');tmp.write_text(json.dumps({'commit':commit,'path':path,'sha256':digest(content)})+'\n');os.replace(tmp,receipt)
            print('CASTLE_GITHUB_PUBLISHED',seed,commit,path,flush=True)


def try_publish(state,repo):
    try:
        publish_pending(state,repo)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        # A failed publication cannot roll back a trained generation. Retry next cycle.
        print('CASTLE_GITHUB_PENDING',repr(e),flush=True)
