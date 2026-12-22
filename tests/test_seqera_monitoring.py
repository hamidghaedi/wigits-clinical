import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.manifest = self.root/'samplesheet.csv'
        self.manifest.write_text('synthetic supplied manifest\n')
        self.workflow = self.root/'workflow'
        self.workflow.mkdir()
        (self.workflow/'run_full_native.sbatch').write_text(
            '#!/bin/bash\nprintf "%s\\n" "$@" > "$CAPTURE"\nexit "${FAKE_EXIT:-0}"\n')
        self.site = self.root/'site.env'
        self.site.write_text(f'RUN_ROOT="{self.root}/runs"\nWIGITS_RUN_ID=SYNTHETIC\n'
            f'WIGITS_WORKFLOW_DIR="{self.workflow}"\nSLURM_ACCOUNT_CPU=test\n')
        self.secret = self.root/'private.env'
        self.secret.write_text('TOWER_ACCESS_TOKEN=synthetic-secret-never-log\nTOWER_WORKSPACE_ID=208589473373456\n')
        self.secret.chmod(0o600)
        commands = self.root/'bin'
        commands.mkdir()
        for name, body in [('sbatch', 'printf "%s\\n" "$@" > "$CAPTURE"; echo 123'), ('squeue', ':')]:
            p=commands/name;p.write_text('#!/bin/bash\n'+body+'\n');p.chmod(0o755)
        self.env = {k:v for k,v in os.environ.items() if not k.startswith(('WIGITS_', 'SLURM_', 'SBATCH_', 'TOWER_', 'BASH_'))}
        self.env.update(PATH=str(commands)+os.pathsep+self.env['PATH'],
            MOHCC_SEQERA_ENV_FILE=str(self.secret),CAPTURE=str(self.root/'capture'))

    def launch(self, *args):
        return subprocess.run(['bash',str(ROOT/'workflow/run_native_fir.sh'),
            '--manifest',str(self.manifest),'--config',str(self.site),*args],
            env=self.env,text=True,capture_output=True)

    def test_monitoring_is_opt_in_and_never_records_token(self):
        result=self.launch('--monitor')
        self.assertEqual(result.returncode,0,result.stderr)
        args=(self.root/'capture').read_text()
        self.assertIn('-with-tower',args)
        self.assertRegex(args.split('-name\n',1)[1].splitlines()[0],r'^mohcc_[0-9_]+$')
        self.assertIn(str(ROOT/'workflow/conf/seqera.config'),args)
        self.assertNotIn('synthetic-secret-never-log',args+result.stdout+result.stderr)
        self.assertEqual((self.root/'runs/SYNTHETIC/package/site.env').read_bytes(),self.site.read_bytes())

    def test_bad_credential_permissions_stop_before_submission(self):
        self.secret.chmod(0o644)
        result=self.launch('--monitor')
        self.assertNotEqual(result.returncode,0)
        self.assertFalse((self.root/'capture').exists())
        self.assertNotIn('synthetic-secret-never-log',result.stdout+result.stderr)

    def test_narval_compute_monitoring_rejected_before_submission(self):
        with self.site.open('a') as f:f.write('WIGITS_SITE_CONFIG=/released/conf/narval.config\n')
        result=self.launch('--monitor')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('--controller login',result.stderr)
        self.assertFalse((self.root/'capture').exists())

    def test_login_resume_preserves_package_and_propagates_exit(self):
        result=self.launch()
        self.assertEqual(result.returncode,0,result.stderr)
        package=self.root/'runs/SYNTHETIC/package'
        before=(package/'site.env').read_bytes()
        self.env['FAKE_EXIT']='7'
        result=self.launch('--monitor','--controller','login','--resume')
        self.assertEqual(result.returncode,7,result.stderr)
        self.assertEqual((package/'site.env').read_bytes(),before)
        self.assertEqual((self.root/'runs/SYNTHETIC/state/head_job.txt').read_text(),'123\n')
        self.assertEqual((self.root/'runs/SYNTHETIC/state/controller_login_exit.txt').read_text(),'7\n')
        self.assertIn('-with-tower',(self.root/'capture').read_text())

    def test_task_config_resume_preserves_package_and_reaches_native_command(self):
        self.assertEqual(self.launch().returncode,0)
        package=self.root/'runs/SYNTHETIC/package'
        before=(package/'site.env').read_bytes()
        config=self.root/'recovery.config';config.write_text('process.withName("ESVEE") { cpus=64 }')
        result=self.launch('--controller','login','--resume','--task-config',str(config))
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((package/'site.env').read_bytes(),before)
        args=(self.root/'capture').read_text().splitlines()
        self.assertEqual(args[-2:],['-c',str(config)])

    def test_task_config_restores_execute_bit_lost_in_worker_transfer(self):
        self.assertEqual(self.launch().returncode,0)
        deployed=self.root/'deployed';deployed.mkdir()
        launcher=deployed/'run_native_fir.sh';launcher.write_bytes((ROOT/'workflow/run_native_fir.sh').read_bytes())
        shim=deployed/'esvee_java17.sh';shim.write_bytes((ROOT/'workflow/esvee_java17.sh').read_bytes());shim.chmod(0o640)
        original=shim.read_bytes();config=self.root/'recovery.config';config.touch()
        result=subprocess.run(['bash',str(launcher),'--manifest',str(self.manifest),'--config',str(self.site),'--controller','login','--resume','--task-config',str(config)],env=self.env,text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(os.access(shim,os.X_OK));self.assertEqual(shim.read_bytes(),original)

    def test_fresh_narval_launch_restores_transferred_java_shim(self):
        shim=self.workflow/'esvee_java17.sh';shim.write_bytes((ROOT/'workflow/esvee_java17.sh').read_bytes());shim.chmod(0o640)
        before=shim.read_bytes()
        with self.site.open('a') as f:f.write('WIGITS_SITE_CONFIG=/released/conf/narval.config\n')
        result=self.launch()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(os.access(shim,os.X_OK));self.assertEqual(shim.read_bytes(),before)

    def test_task_config_requires_resume(self):
        config=self.root/'recovery.config';config.touch()
        result=self.launch('--task-config',str(config))
        self.assertNotEqual(result.returncode,0)
        self.assertFalse((self.root/'capture').exists())

    def test_login_controller_cannot_bypass_dependencies(self):
        result=self.launch('--controller','login','--dependency','afterok:123')
        self.assertNotEqual(result.returncode,0)
        self.assertFalse((self.root/'capture').exists())

    def test_offline_monitor_plugin_is_pinned_and_not_global(self):
        text=(ROOT/'workflow/conf/seqera.config').read_text()
        self.assertIn("nf-tower@1.28.1",text)
        self.assertIn("nf-schema@2.7.2",text)
        self.assertNotIn('tower.enabled',text)
        self.assertNotIn('accessToken',text)


if __name__ == '__main__':
    unittest.main()
