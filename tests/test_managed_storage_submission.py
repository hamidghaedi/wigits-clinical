"""Storage-only retry must not re-enter native/CH/neo after successful analysis."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class ManagedSubmissionTests(unittest.TestCase):
    def test_completed_science_resume_only_submits_scratch_release_job(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);run=root/'analysis';package=run/'package';state=run/'state/data_management';package.mkdir(parents=True);state.mkdir(parents=True)
            (state/'analysis_completed.json').write_text('{"status":"COMPLETED"}')
            (package/'site.env').write_text('SLURM_ACCOUNT_CPU=synthetic\n')
            (package/'data_management.json').write_text('{}')
            # Deliberately no workflow scripts/resources/FASTQs exist. Any
            # attempted analysis would fail rather than be silently mocked.
            (package/'workflow').symlink_to(ROOT/'workflow',target_is_directory=True)
            fake=root/'bin';fake.mkdir();log=root/'sbatch.json'
            (fake/'sbatch').write_text('#!/usr/bin/env python3\nimport json,sys\nfrom pathlib import Path\nPath('+repr(str(log))+').write_text(json.dumps(sys.argv[1:]))\nprint(999)\n');(fake/'sbatch').chmod(0o755)
            env=dict(os.environ,PATH=str(fake)+os.pathsep+os.environ['PATH'])
            p=subprocess.run(['bash',str(ROOT/'workflow/run_managed_native.sh'),str(package),'SYNTHETIC'],env=env,text=True,capture_output=True)
            self.assertEqual(p.returncode,0,p.stderr)
            args=json.loads(log.read_text());self.assertIn('--wait',args);self.assertIn('--stage',args)
            self.assertEqual((state/'head_job.txt').read_text().strip(),'999')

    def test_returned_case_does_not_submit_another_return(self):
        with tempfile.TemporaryDirectory() as td:
            run=Path(td);d=run/'state/data_management';d.mkdir(parents=True);(d/'returned.json').write_text('{}')
            env=dict(os.environ,WIGITS_WORKFLOW_DIR=str(ROOT/'workflow'))
            p=subprocess.run(['bash',str(ROOT/'workflow/run_data_management.sbatch'),'--stage',str(run),'unused-config'],env=env,text=True,capture_output=True)
            self.assertEqual(p.returncode,0,p.stderr)

if __name__=='__main__':unittest.main()
