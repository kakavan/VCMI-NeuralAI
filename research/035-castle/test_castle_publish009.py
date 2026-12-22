import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from castle_publish009 import comparisons,publish,PREFIX,BRANCH

class Tests(unittest.TestCase):
    def test_compare(self):
        r={'seed':1,'turn':2,'side':1,'policies':['B','A'],'root_sha256':'x','complete':True,'baseline_action':10,'qwen_actions':[12], 'outcomes':[{'action':10,'terminal_loss_pct':[90,80]},{'action':11,'terminal_loss_pct':[70,100]},{'action':12,'terminal_loss_pct':[60,100]}]}
        p={'seed':1,'turn':2,'team':'A','action':12,'root_sha256':'x','reason':'cover'}
        report={'roots':[r],'accepted_seeds':[1],'qwen':{'plans':[p]}}
        z=comparisons(report)[0];self.assertEqual(z['versus_baseline']['enemy_gain_pp'],20);self.assertEqual(z['versus_previous_best']['own_loss_change_pp'],-10)
        report['accepted_seeds']=[];self.assertEqual(comparisons(report)[0]['status'],'excluded_lane')
        report['accepted_seeds']=[1];p['action']=13
        with self.assertRaises(ValueError):comparisons(report)
    def test_git(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);bare=root/'remote.git';repo=root/'repo'
            def run(*a):return subprocess.check_output(a,stderr=subprocess.STDOUT)
            run('git','init','--bare',str(bare));run('git','init',str(repo));run('git','-C',str(repo),'config','user.email','test@example.invalid');run('git','-C',str(repo),'config','user.name','Test')
            run('git','-C',str(repo),'commit','--allow-empty','-m','initial');run('git','-C',str(repo),'remote','add','origin',str(bare));run('git','-C',str(repo),'push','origin',f'HEAD:refs/heads/{BRANCH}')
            head=run('git','-C',str(repo),'rev-parse','HEAD');path=PREFIX+'/1/report.json';raw=b'{"test":1}\n'
            sha=publish(repo,path,raw);self.assertEqual(publish(repo,path,raw),sha);self.assertEqual(run('git','-C',str(repo),'rev-parse','HEAD'),head)
            with self.assertRaises(ValueError):publish(repo,path,b'changed')
            self.assertEqual(run('git','-C',str(repo),'status','--porcelain'),b'')
if __name__=='__main__':unittest.main()
