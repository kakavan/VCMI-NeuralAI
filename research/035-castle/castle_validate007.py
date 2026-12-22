from collections import Counter
from castle_night004 import require
from castle_round007 import accepted_seeds,verify_limit

def accepted_report(report,batch,start):
    good=accepted_seeds(report['lanes'],range(start,start+8))
    require(sorted(good)==report['accepted_seeds'] and sorted(set(range(start,start+8))-good)==report['excluded_seeds'],'accepted manifest')
    for s in report['excluded_seeds']:
        lane=[r for r in report['lanes'] if r['seed']==s][0]
        rows=[r for r in report['rows'] if r['seed']==s]
        rejected=[r for r in rows if r['status']=='ROUND_LIMIT']
        require(len(rejected)==1 and rejected[0]['case']==lane['excluded_case'] and all(r['status'] in ('PASS','ROUND_LIMIT') for r in rows),'excluded lane evidence')
        row=rejected[0];require(verify_limit(batch/f"seed-{s}"/row['case'],row,report['model_sha256'])==row['round_limit'],'excluded diagnostic')
    return {**report,'lanes':[r for r in report['lanes'] if r['seed'] in good],'rows':[r for r in report['rows'] if r['seed'] in good],'roots':[r for r in report['roots'] if r['seed'] in good]}

def validate(report, start, commit, seeds):
    require(report['status']=='CASTLE_POLICY_COLLECTION_COMPLETE' and report['original_data_unchanged'] is True, 'batch rejected')
    require(report['faction']=='castle' and report['training'] is False and report['task_commit']==commit, 'batch identity')
    require(seeds and seeds<=set(range(start,start+8)),'accepted seed subset')
    lanes = report['lanes']
    require(len(lanes)==len(seeds) and {r['seed'] for r in lanes}==seeds and all(r['status']=='PASS' for r in lanes), 'lane coverage')
    rows = {r['case']:r for r in report['rows']}
    require(len(rows)==len(report['rows']), 'duplicate case')
    for r in rows.values():
        require(r['seed'] in seeds and r['status']=='PASS' and r['returncode']==0 and not any(r[k] for k in ('timeout','leftover_group','forced_cleanup','group_present_after_cleanup')), 'worker gate')
        require(r['initial_values']==[500,500] and r['loss_pct']==[100*(a-b)/a for a,b in zip(r['initial_values'],r['final_values'])], 'loss arithmetic')
        require([r['left'],r['right']]==report['policy_plan'][str(r['seed'])], 'policy pair')
    for s in seeds:
        a,b = (rows[f'{s}-{tag}'] for tag in ('baseline','control'))
        require(all(a[k]==b[k] for k in ('winner','decisions','final_values','initial_graph_sha256')), 'control summary')
    roots=report['roots']; keys=set(); hashes=set(); types=Counter()
    for r in roots:
        key=(r['seed'],r['turn']); side=r['side']; outcomes=r['outcomes']
        require(key not in keys and r['seed'] in seeds and side in (0,1) and r['complete'] is True, 'root gate')
        keys.add(key); hashes.add(r['root_sha256'])
        require(r['policies']==report['policy_plan'][str(r['seed'])], 'root policies')
        require(len(outcomes)==len(r['actions'])==len(set(r['actions'])) and {o['action'] for o in outcomes}==set(r['actions']) and r['baseline_action'] in r['actions'], 'action coverage')
        for o in outcomes:
            q=rows[o['case']]
            expected=f"{r['seed']}-baseline" if o['action']==r['baseline_action'] else f"{r['seed']}-t{r['turn']}-a{o['action']}"
            require(o['case']==expected and q['seed']==r['seed'] and o['side']==side and o['turn']==r['turn'] and o['winner']==q['winner'] and o['terminal_loss_pct']==[q['loss_pct'][side],q['loss_pct'][1-side]], 'outcome join')
            require(o['action_type'] in range(5), 'action type'); types[str(o['action_type'])]+=1
    require(all({r['side'] for r in roots if r['seed']==s}=={0,1} for s in seeds), 'root sides')
    return dict(battles=len(rows),decisions=sum(sum(r['decisions']) for r in rows.values()),roots=len(roots),actions=sum(types.values()),types=dict(types),root_hashes=sorted(hashes))


