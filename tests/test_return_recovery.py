"""Permission failures, failed-task history, and storage-only recovery."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import fir_data_management as dm


class ReturnClientTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.receipt=self.root/'rc2_task.json'
        self.request=self.receipt.with_suffix('.request.json')
        dm.save(self.receipt,dict(task_id='old'));dm.save(self.request,dict(submission_id='old-submission'))
        self.client=dm.Globus();self.commands=[]
        self.status='FAILED';self.posts=[]

    def api(self,*args):
        self.commands.append(args)
        if args[:2]==('task','show'):return dict(task_id=args[2],status=self.status)
        if args[:3]==('api','transfer','GET'):return dict(value='new-submission')
        if args[:3]==('api','transfer','POST'):
            self.posts.append(dm.read(args[-1]));return dict(task_id='new')
        raise AssertionError(args)

    def test_terminal_retry_requires_explicit_flag_and_preserves_old_receipts(self):
        before=(self.receipt.read_bytes(),self.request.read_bytes())
        with patch.object(self.client,'call',side_effect=self.api):
            with self.assertRaisesRegex(ValueError,'--retry-failed'):
                self.client.transfer(self.receipt,'FIR','RC2',[('/nearline/a','/NAS/a')])
        self.assertEqual(before,(self.receipt.read_bytes(),self.request.read_bytes()));self.assertFalse(self.posts)

    def test_retry_archives_failed_request_and_uses_new_submission_id(self):
        dm.save(self.root/'rc2_status.json',dict(status='FAILED',nice_status='PERMISSION_DENIED'))
        with patch.object(self.client,'call',side_effect=self.api):
            task=self.client.transfer(self.receipt,'FIR','RC2',[('/nearline/a','/NAS/a')],retry_failed=True)
        self.assertEqual(task,'new');self.assertEqual(dm.read(self.receipt)['task_id'],'new')
        history=self.root/'attempts/rc2_task/old'
        self.assertEqual(dm.read(history/'rc2_task.request.json')['submission_id'],'old-submission')
        self.assertEqual(dm.read(history/'terminal_status.json')['status'],'FAILED')
        self.assertEqual(dm.read(history/'rc2_status.json')['nice_status'],'PERMISSION_DENIED')
        self.assertEqual(self.posts[0]['submission_id'],'new-submission')
        self.assertTrue(self.posts[0]['verify_checksum']);self.assertIn('deadline',self.posts[0])
        self.assertEqual(self.posts[0]['DATA'][0]['source_path'],'/nearline/a')

    def test_active_inactive_and_successful_tasks_are_never_duplicated(self):
        for status in ('ACTIVE','INACTIVE','SUCCEEDED'):
            self.status=status
            with patch.object(self.client,'call',side_effect=self.api):
                self.assertEqual(self.client.transfer(self.receipt,'FIR','RC2',[],retry_failed=True),'old')
        self.assertFalse(self.posts);self.assertFalse((self.root/'attempts').exists())

    def test_failed_resubmission_reuses_new_request_not_failed_submission_id(self):
        original=self.api;failed=True
        def uncertain(*args):
            nonlocal failed
            if args[:3]==('api','transfer','POST') and failed:
                failed=False;raise subprocess.CalledProcessError(1,args)
            return original(*args)
        with patch.object(self.client,'call',side_effect=uncertain):
            with self.assertRaises(subprocess.CalledProcessError):
                self.client.transfer(self.receipt,'FIR','RC2',[],retry_failed=True)
            self.assertFalse(self.receipt.exists());new_request=self.request.read_bytes()
            self.assertEqual(self.client.transfer(self.receipt,'FIR','RC2',[],retry_failed=True),'new')
        self.assertEqual(new_request,self.request.read_bytes());self.assertEqual(len(self.posts),1)

    def test_permission_denied_logs_and_cancels_only_affected_task_without_waiting(self):
        calls=[]
        def api(*args):
            calls.append(args)
            if args[:2]==('task','show'):return dict(status='ACTIVE',nice_status='PERMISSION_DENIED',faults=290)
            if args[0]=='api':return dict(DATA=[dict(code='PERMISSION_DENIED',details='STOR /NAS/a')])
            return {}
        with patch.object(self.client,'call',side_effect=api),patch.object(dm.time,'sleep',side_effect=AssertionError('must stop')),contextlib.redirect_stdout(io.StringIO()) as log:
            with self.assertRaisesRegex(ValueError,'PERMISSION_DENIED'):self.client.wait('bad',self.root/'rc2_status.json')
        self.assertIn(('task','cancel','bad'),calls);self.assertIn('PERMISSION_DENIED',log.getvalue())
        self.assertEqual(dm.read(self.root/'rc2_status.events.json')['DATA'][0]['details'],'STOR /NAS/a')

    def test_event_lookup_failure_still_cancels_permission_task(self):
        def api(*args):
            if args[:2]==('task','show'):return dict(status='ACTIVE',nice_status='PERMISSION_DENIED')
            if args[0]=='api':raise subprocess.CalledProcessError(1,args)
            return {}
        with patch.object(self.client,'call',side_effect=api) as call:
            with self.assertRaisesRegex(ValueError,'PERMISSION_DENIED'):self.client.wait('bad',self.root/'status.json')
        self.assertIn(unittest.mock.call('task','cancel','bad'),call.call_args_list)

    def test_transient_faults_can_recover_without_cancellation(self):
        result=[dict(status='ACTIVE',nice_status='CONNECT_FAILED',faults=290),dict(status='SUCCEEDED',files_transferred=6)]
        with patch.object(self.client,'task',side_effect=result),patch.object(dm.time,'sleep') as sleep,patch.object(self.client,'call',side_effect=AssertionError('do not cancel')):
            self.assertEqual(self.client.wait('recover',self.root/'status.json')['status'],'SUCCEEDED')
        sleep.assert_called_once_with(30)

    def test_wait_budget_stops_before_default_24h_slurm_limit(self):
        self.assertEqual(self.client.transfer_timeout,23*3600)
        with patch.object(self.client,'task',return_value=dict(status='ACTIVE',nice_status='OK')),patch.object(dm.time,'monotonic',side_effect=[0,23*3600]),patch.object(self.client,'call',return_value={}) as call:
            with self.assertRaisesRegex(ValueError,'globus_transfer_timeout_seconds'):self.client.wait('slow',self.root/'status.json')
        call.assert_called_once_with('task','cancel','slow')

    def test_shell_return_only_never_enters_science_qc_or_stage(self):
        fake=self.root/'python';fake.write_text('#!/usr/bin/env python3\nimport json,sys\nprint("ARGS="+json.dumps(sys.argv[1:]))\n');fake.chmod(0o700)
        script=Path(dm.__file__).parent/'run_data_management.sbatch'
        env=dict(os.environ,WIGITS_WORKFLOW_DIR=str(script.parent),WIGITS_QC_PYTHON=str(fake))
        result=subprocess.run(['bash',str(script),'--return-only','/saved/run','/saved/policy','--retry-failed'],env=env,capture_output=True,text=True,check=True)
        args=json.loads(next(x[5:] for x in result.stdout.splitlines() if x.startswith('ARGS=')))
        self.assertEqual(args,[str(script.parent/'fir_data_management.py'),'transfer','--run-dir','/saved/run','--config','/saved/policy','--apply','--return-only','--retry-failed'])
        self.assertIn('storage entry=--return-only',result.stdout);self.assertIn('storage exit=0',result.stderr)

    def test_real_cli_subprocess_permission_failure_and_terminal_retry(self):
        # Exercise the real subprocess/JSON protocol; only synthetic temp data.
        fake=self.root/'globus'; state=self.root/'cli_state.json'
        dm.save(state,dict(status='ACTIVE',nice_status='PERMISSION_DENIED',posts=0))
        fake.write_text('''#!/usr/bin/env python3
import json,pathlib,sys
p=pathlib.Path(__file__).with_name('cli_state.json');d=json.loads(p.read_text());a=sys.argv[1:]
if a[:2]==['task','show']:r=dict(status=d['status'],nice_status=d.get('nice_status'),task_id=a[2])
elif a[:2]==['task','cancel']:d['status']='FAILED';r={}
elif a[:3]==['api','transfer','GET']:
 r={'DATA':[{'code':'PERMISSION_DENIED','details':'STOR /NAS/test'}]} if 'event_list' in a[3] else {'value':'fresh-submission'}
elif a[:3]==['api','transfer','POST']:d['posts']+=1;d['status']='SUCCEEDED';d['nice_status']='';r={'task_id':'fresh-task'}
else:raise SystemExit(2)
p.write_text(json.dumps(d));print(json.dumps(r))
''');fake.chmod(0o700)
        client=dm.Globus(str(fake))
        with self.assertRaisesRegex(ValueError,'PERMISSION_DENIED'):client.wait('old',self.root/'rc2_status.json')
        self.assertEqual(dm.read(state)['status'],'FAILED')
        task=client.transfer(self.receipt,'FIR','RC2',[('/nearline/test','/NAS/test')],retry_failed=True)
        self.assertEqual(client.wait(task,self.root/'rc2_status.json')['status'],'SUCCEEDED')
        self.assertEqual(dm.read(state)['posts'],1)
        self.assertEqual(dm.read(self.root/'attempts/rc2_task/old/rc2_task.request.json')['submission_id'],'old-submission')

if __name__=='__main__':unittest.main()
