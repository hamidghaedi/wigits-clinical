"""Login/nohup ownership, compute handoff, restart and custody."""
import fcntl
import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import fir_data_management as dm
import test_fir_data_management as fixtures

FAKE_CLI='''#!/usr/bin/env python3
import json,pathlib,shutil,sys,time
root=pathlib.Path(__file__).parent;p=root/'transport.json';d=json.loads(p.read_text());a=sys.argv[1:]
with (root/'cli_calls.jsonl').open('a') as f:f.write(json.dumps(a)+'\\n')
if a[:3]==['api','transfer','GET']:
 if 'event_list' in a[3]:r={'DATA':[{'code':'PERMISSION_DENIED','details':'STOR synthetic destination'}]}
 else:d['submissions']+=1;r={'value':'submission-'+str(d['submissions'])}
elif a[:3]==['api','transfer','POST']:
 req=json.loads(pathlib.Path(a[a.index('--body-file')+1]).read_text());task='task-'+str(d['submissions']);is_return=req['destination_endpoint']=='RC2'
 d['tasks'][task]={'status':'ACTIVE','nice_status':'PERMISSION_DENIED'} if is_return and d.get('deny') else {'status':'SUCCEEDED'}
 if d['tasks'][task]['status']=='SUCCEEDED':
  for item in req['DATA']:
   src=pathlib.Path(item['source_path']);dst=pathlib.Path(item['destination_path']);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
 r={'task_id':task}
elif a[:2]==['task','show']:
 while (root/'pause').exists():time.sleep(.01)
 r=dict(d['tasks'][a[2]],task_id=a[2])
elif a[:2]==['task','cancel']:d['tasks'][a[2]]={'status':'FAILED'};r={}
elif a[0]=='ls':
 q=pathlib.Path(a[1].split(':',1)[1]);r={'DATA':[dict(name=x.name,type='dir' if x.is_dir() else 'file',user='hghaedi',group='hghaedi',permissions=format(x.stat().st_mode&0o7777,'04o'),link_target=None) for x in q.iterdir()]}
elif a[0]=='stat':
 q=pathlib.Path(a[1].split(':',1)[1]);r={'type':'dir' if q.is_dir() else 'file','size':q.stat().st_size} if q.exists() else {'code':'NotFound'}
elif a[0]=='mkdir':pathlib.Path(a[1].split(':',1)[1]).mkdir(parents=True,exist_ok=True);r={}
elif a[0]=='rm':pathlib.Path(a[1].split(':',1)[1]).unlink();r={}
else:raise SystemExit(2)
p.write_text(json.dumps(d));print(json.dumps(r))
'''


class LoginStorageTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.StorageTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root;self.run=self.fixture.run;self.cfg=self.fixture.cfg
        self.st=dm.state(self.run)
        dm.save(self.st/'analysis_completed.json',dict(status='COMPLETED'))
        self.cli=self.root/'globus';self.cli.write_text(FAKE_CLI);self.cli.chmod(0o700)
        dm.save(self.root/'transport.json',dict(submissions=0,tasks={}))
        self.cfg['globus']=str(self.cli);self.policy=self.root/'policy.json';dm.save(self.policy,self.cfg)
        self.env=patch.dict(os.environ);self.env.start();self.addCleanup(self.env.stop)
        os.environ.pop('SLURM_JOB_ID',None)

    def done(self):
        stop=time.monotonic()+15
        while time.monotonic()<stop:
            p=self.st/'login_controller.json'
            if p.exists() and dm.read(p)['status'] in ('COMPLETED','FAILED'):
                # Let the child release the lock before fixture removal.
                with (self.st/'.login_controller.lock').open('a') as f:fcntl.flock(f,fcntl.LOCK_EX)
                for child in dm._CONTROLLERS:
                    if child.pid==dm.read(p)['pid']:child.wait(timeout=5)
                return dm.read(p)
            time.sleep(.05)
        self.fail('controller did not finish: '+str(list((self.run/'logs').glob('*'))))

    def test_compute_node_cannot_start_controller_or_call_transfer_cli(self):
        with patch.dict(os.environ,SLURM_JOB_ID='synthetic'):
            with self.assertRaisesRegex(ValueError,'login node'):
                dm.start_controller(self.run,self.cfg,self.policy)
            p=subprocess.run([sys.executable,str(Path(dm.__file__)),'transfer','--run-dir',str(self.run),'--config',str(self.policy),'--apply'],capture_output=True,text=True)
        self.assertEqual(p.returncode,2);self.assertIn('login node',p.stderr)
        self.assertFalse((self.root/'cli_calls.jsonl').exists())

    def test_real_nohup_archive_handoff_and_success_cleanup(self):
        original=(self.st/'analysis_completed.json').read_bytes()
        started=dm.start_controller(self.run,self.cfg,self.policy)
        self.assertEqual(started['host'],dm.socket.gethostname());self.assertIn('storage-login-',started['log'])
        result=self.done();self.assertEqual(result['status'],'COMPLETED',result)
        self.assertEqual((self.st/'analysis_completed.json').read_bytes(),original)
        self.assertEqual(dm.read(self.st/'stage_released.json')['status'],'RELEASED')
        self.assertTrue((self.st/'returned.json').is_file())
        self.assertEqual(len(list((self.root/'NAS').rglob('*.bam'))),3)
        self.assertFalse(list((self.root/'nearline').rglob('*.bam')))
        with (self.st/'.login_controller.lock').open('a') as f:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)

    def test_second_start_reuses_controller_without_second_transfer(self):
        pause=self.root/'pause';pause.touch();self.addCleanup(pause.unlink,missing_ok=True)
        first=dm.start_controller(self.run,self.cfg,self.policy)
        try:
            second=dm.start_controller(self.run,self.cfg,self.policy)
            self.assertEqual(first['pid'],second['pid'])
            self.assertEqual(os.getsid(first['pid']),first['pid'])
            os.kill(first['pid'],signal.SIGHUP)
            time.sleep(.05);os.kill(first['pid'],0)
        finally:pause.unlink(missing_ok=True)
        self.assertEqual(self.done()['status'],'COMPLETED')
        self.assertEqual(dm.read(self.root/'transport.json')['submissions'],3)

    def test_return_only_restarts_failed_task_without_analysis_or_restage(self):
        dm.transfer(self.run,self.cfg,True,fixtures.FakeGlobus(),stage_only=True)
        dm.save(self.st/'rc2_task.json',dict(task_id='old'))
        dm.save(self.st/'rc2_task.request.json',dict(submission_id='old-submission'))
        dm.save(self.root/'transport.json',dict(submissions=0,tasks={'old':dict(status='FAILED')}))
        before=(self.st/'nearline_staged.json').read_bytes()
        dm.start_controller(self.run,self.cfg,self.policy,mode='return-only',retry_failed=True)
        result=self.done();self.assertEqual(result['status'],'COMPLETED',result)
        self.assertEqual(before,(self.st/'nearline_staged.json').read_bytes())
        self.assertEqual(dm.read(self.root/'transport.json')['submissions'],2)
        self.assertEqual(dm.read(self.st/'attempts/rc2_task/old/rc2_task.request.json')['submission_id'],'old-submission')

    def test_permission_failure_keeps_all_nearline_files_and_can_restart(self):
        transport=dm.read(self.root/'transport.json');transport['deny']=True;dm.save(self.root/'transport.json',transport)
        dm.start_controller(self.run,self.cfg,self.policy)
        result=self.done();self.assertEqual(result['status'],'FAILED');self.assertIn('PERMISSION_DENIED',result['error'])
        self.assertEqual(len([p for p in (self.root/'nearline').rglob('*') if p.is_file()]),6)
        self.assertFalse((self.st/'returned.json').exists());self.assertTrue((self.st/'stage_released.json').exists())
        transport=dm.read(self.root/'transport.json');transport['deny']=False;dm.save(self.root/'transport.json',transport)
        dm.start_controller(self.run,self.cfg,self.policy,mode='return-only',retry_failed=True)
        result=self.done();self.assertEqual(result['status'],'COMPLETED',result)

    def test_watcher_waits_for_compute_readiness_before_any_transfer(self):
        calls=[]
        def ready(_):
            self.assertFalse(calls);dm.request_stage(self.run)
        def transfer(*args,**kwargs):
            calls.append(kwargs)
            return dict(status='STAGED' if kwargs.get('stage_only') else 'RETURNED',task_id='synthetic')
        with patch.object(dm.time,'sleep',side_effect=ready),patch.object(dm,'transfer',side_effect=transfer):
            dm.serve_controller(self.run,self.cfg,mode='watch',log='synthetic.log')
        self.assertEqual(len(calls),2);self.assertTrue(calls[0]['stage_only']);self.assertTrue(calls[1]['return_only'])

    def test_failed_analysis_stops_watcher_without_transfer_or_cleanup(self):
        with patch.object(dm.subprocess,'run',return_value=subprocess.CompletedProcess([],0,stdout='FAILED|\n')),patch.object(dm,'transfer',side_effect=AssertionError('do not transfer')):
            with self.assertRaisesRegex(ValueError,'before storage readiness'):
                dm.serve_controller(self.run,self.cfg,mode='watch',analysis_job='123',log='synthetic.log')
        self.assertEqual(dm.read(self.st/'login_controller.json')['status'],'FAILED')
        self.assertEqual(len(list((self.run/'results').rglob('*.bam'))),3)

    def test_accounting_timeout_does_not_stop_readiness_handoff(self):
        def ready(_):dm.request_stage(self.run)
        with patch.object(dm.subprocess,'run',side_effect=subprocess.TimeoutExpired('sacct',30)),patch.object(dm.time,'sleep',side_effect=ready),patch.object(dm,'transfer',return_value=dict(status='STAGED',task_id='synthetic')):
            dm.serve_controller(self.run,self.cfg,mode='watch',analysis_job='123',log='synthetic.log')
        self.assertEqual(dm.read(self.st/'login_controller.json')['status'],'COMPLETED')

    def test_failed_login_analysis_head_stops_watcher_without_transfer(self):
        ended=self.run/'state/controller_login_exit.txt';ended.write_text('1\n')
        os.utime(ended,(time.time()+2,time.time()+2))
        with patch.object(dm,'transfer',side_effect=AssertionError('do not transfer')):
            with self.assertRaisesRegex(ValueError,'Login analysis head ended'):
                dm.serve_controller(self.run,self.cfg,mode='watch',log='synthetic.log')

    def test_historical_qc_bootstrap_in_compute_uses_only_file_handoff(self):
        workflow=self.root/'bootstrap_workflow';workflow.mkdir()
        capture=self.root/'bootstrap.jsonl'
        stub='''import json,sys
from pathlib import Path
with Path(%s).open('a') as f:f.write(json.dumps(sys.argv[1:])+"\\n")
if 'preflight' in sys.argv:raise SystemExit('compute must not preflight Globus')
''' % repr(str(capture))
        for name in ('fir_data_management.py','managed_native.py'):(workflow/name).write_text(stub)
        dm.save(self.st/'early_cleanup.json',dict(status='COMPLETE'))
        env=dict(os.environ,WIGITS_WORKFLOW_DIR=str(workflow),WIGITS_QC_PYTHON=sys.executable,SLURM_JOB_ID='synthetic')
        script=Path(dm.__file__).parent/'bootstrap_fir_storage.sbatch'
        result=subprocess.run(['bash',str(script),str(self.run),str(self.policy)],env=env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual([json.loads(line)[0] for line in capture.read_text().splitlines()],['existing-input','existing-complete','request-stage','wait-stage'])

    def test_compute_waits_for_release_not_for_rc2_completion(self):
        dm.save(self.st/'stage_released.json',dict(status='RELEASED'))
        with patch.dict(os.environ,SLURM_JOB_ID='synthetic'):
            self.assertEqual(dm.wait_stage(self.run)['status'],'RELEASED')
        self.assertFalse((self.st/'returned.json').exists())

    def test_compute_surfaces_failed_staging_and_log_path(self):
        dm.save(self.st/'login_controller.json',dict(status='FAILED',error='permission denied',log='/saved/storage.log'))
        with self.assertRaisesRegex(ValueError,'permission denied.*storage.log'):dm.wait_stage(self.run)

    def test_fast_head_waits_for_login_startup_acknowledgment(self):
        def acknowledge(_):dm.save(self.st/'stage_released.json',dict(status='RELEASED'))
        with patch.object(dm.time,'sleep',side_effect=acknowledge):
            self.assertEqual(dm.wait_stage(self.run)['status'],'RELEASED')

    def test_native_launcher_automatically_starts_watcher_after_head_submission(self):
        root=self.root/'launcher';workflow=root/'workflow';workflow.mkdir(parents=True)
        (workflow/'run_full_native.sbatch').touch()
        capture=root/'start.json'
        (workflow/'fir_data_management.py').write_text('import json,sys\nfrom pathlib import Path\n'
            'if sys.argv[1]=="start":Path('+repr(str(capture))+').write_text(json.dumps(sys.argv[1:]))\nprint("{}")\n')
        policy=root/'policy.json';dm.save(policy,dict(worker='fir'))
        sheet=root/'samplesheet.csv';sheet.write_text('synthetic prepared manifest\n')
        site=root/'site.env';site.write_text(f'RUN_ROOT="{root}/analysis"\nWIGITS_RUN_ID=SYNTHETIC\n'
            f'WIGITS_WORKFLOW_DIR="{workflow}"\nSLURM_ACCOUNT_CPU=synthetic\n'
            f'export WIGITS_QC_PYTHON="{sys.executable}" WIGITS_DATA_MANAGEMENT_CONFIG="{policy}" WIGITS_STORAGE_CONTROLLER=login-nohup\n')
        commands=root/'bin';commands.mkdir();sbatch=commands/'sbatch'
        sbatch.write_text('#!/bin/sh\nprintf "34567\\n"\n');sbatch.chmod(0o700)
        env={k:v for k,v in os.environ.items() if not k.startswith(('WIGITS_','SLURM_','SBATCH_'))}
        env['PATH']=str(commands)+os.pathsep+env['PATH']
        launcher=Path(dm.__file__).parent/'run_native_fir.sh'
        result=subprocess.run(['bash',str(launcher),'--manifest',str(sheet),'--config',str(site),'--dependency','afterok:99'],env=env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        args=dm.read(capture);self.assertEqual(args[:3],['start','--mode','watch'])
        self.assertEqual(args[-2:],['--analysis-job','34567'])
        self.assertEqual((root/'analysis/SYNTHETIC/state/head_job.txt').read_text().strip(),'34567')

if __name__=='__main__':unittest.main()
