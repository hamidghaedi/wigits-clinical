"""Check configuration discovery before module loading or any scheduler work."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class LauncherConfigTests(unittest.TestCase):
    def test_explicit_run_root_and_historical_default(self):
        config = Path(__file__).resolve().parents[1] / 'workflow/conf/frontenac_paths.env'
        base = {k: v for k, v in os.environ.items() if k != 'WIGITS_RUN_ROOT'}
        for extra, expected in [({}, '/global/scratch/hpc6049/wigits_runs'),
                                ({'WIGITS_RUN_ROOT': '/synthetic/new/runs'}, '/synthetic/new/runs')]:
            result = subprocess.run(['bash', '-c', 'source "$1"; printf "%s" "$RUN_ROOT"',
                                     'bash', str(config)], env={**base, **extra},
                                    check=True, capture_output=True, text=True)
            self.assertEqual(result.stdout, expected)

    def test_frontenac_exclusions_are_exported_merged_and_idempotent(self):
        config = Path(__file__).resolve().parents[1] / 'workflow/conf/frontenac_paths.env'
        base = {k: v for k, v in os.environ.items() if k != 'WIGITS_SLURM_EXCLUDE_NODES'}
        for supplied, expected in [('', 'frnt130'), ('frnt107', 'frnt107,frnt130'),
                                   ('frnt107,frnt130', 'frnt107,frnt130')]:
            env = dict(base, WIGITS_SLURM_EXCLUDE_NODES=supplied)
            command = 'source "$1"; source "$1"; env | sed -n "s/^WIGITS_SLURM_EXCLUDE_NODES=//p"'
            result = subprocess.run(['bash', '-c', command, 'bash', str(config)],
                                    env=env, check=True, capture_output=True, text=True)
            self.assertEqual(result.stdout.strip(), expected)

    def test_frontenac_native_controller_receives_site_exclusions(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); workflow = folder/'workflow'; workflow.mkdir()
            (workflow/'run_full_native.sbatch').touch()
            manifest = folder/'samples.csv'; manifest.write_text('synthetic supplied manifest\n')
            site = folder/'site.env'
            site.write_text('source '+str(root/'workflow/conf/frontenac_paths.env')+'\n'
                + 'RUN_ROOT='+str(folder/'runs')+'\nWIGITS_RUN_ID=SITE_CANARY\n'
                + 'WIGITS_WORKFLOW_DIR='+str(workflow)+'\n')
            commands = folder/'bin'; commands.mkdir()
            stub = commands/'sbatch'
            stub.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$CAPTURE"\necho 12345\n')
            stub.chmod(0o755)
            env = {k:v for k,v in os.environ.items() if not k.startswith(('WIGITS_', 'SBATCH_')) and k!='BASH_ENV'}
            env.update(PATH=str(commands)+os.pathsep+env['PATH'], CAPTURE=str(folder/'captured.txt'))
            result = subprocess.run(['bash', str(root/'workflow/run_native_fir.sh'),
                '--manifest',str(manifest),'--config',str(site)],env=env,text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            args=(folder/'captured.txt').read_text().splitlines()
            self.assertIn('--exclude=frnt130',args)
            self.assertIn('--account=def-hpcg6049_cpu',args)
            self.assertIn('--time=4-00:00:00',args)
            self.assertFalse(any(arg.startswith('--partition') for arg in args))

    def test_checkout_and_slurm_spool_paths(self):
        launcher = Path(__file__).resolve().parents[1] / "workflow/run_oncoanalyser_frontenac.sh"
        prefix = launcher.read_text().split("source /cvmfs/", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = root / "checkout/workflow"
            (workflow / "conf").mkdir(parents=True)
            (workflow / "conf/frontenac_paths.env").write_text("CONFIG_FOUND=yes\n")
            spool = root / "spool"
            spool.mkdir()
            for name, script_dir, extra, expected in [
                ("direct", workflow, {}, 0),
                ("sbatch", spool, {"SLURM_SUBMIT_DIR": str(workflow.parent)}, 0),
                ("override", spool, {"WIGITS_WORKFLOW_DIR": str(workflow)}, 0),
                ("missing", spool, {"SLURM_SUBMIT_DIR": str(root)}, 2),
            ]:
                with self.subTest(name=name):
                    script = script_dir / "slurm_script"
                    script.write_text(prefix + '\nprintf "%s" "$CONFIG_FOUND"\n')
                    env = {k: v for k, v in os.environ.items()
                           if k not in {"SLURM_SUBMIT_DIR", "WIGITS_WORKFLOW_DIR"}}
                    result = subprocess.run(["bash", str(script)], env={**env, **extra},
                                            text=True, capture_output=True)
                    self.assertEqual(result.returncode, expected, result.stderr)
                    if expected == 0:
                        self.assertEqual(result.stdout, "yes")
                    else:
                        self.assertIn("workflow configuration not found", result.stderr)


if __name__ == "__main__":
    unittest.main()
