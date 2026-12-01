"""Storage-only retry must not re-enter native/CH/neo after successful analysis."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class ManagedSubmissionTests(unittest.TestCase):
    def test_completed_science_resume_only_requests_login_storage(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);run=root/'analysis';package=run/'package';state=run/'state/data_management';package.mkdir(parents=True);state.mkdir(parents=True)
            (state/'analysis_completed.json').write_text('{"status":"COMPLETED"}')
            (package/'site.env').write_text('SLURM_ACCOUNT_CPU=synthetic\n')
            (package/'data_management.json').write_text('{"worker":"fir"}')
            (state/'stage_released.json').write_text('{"status":"RELEASED"}')
            # Deliberately no workflow scripts/resources/FASTQs exist. Any
            # attempted analysis would fail rather than be silently mocked.
            (package/'workflow').symlink_to(ROOT/'workflow',target_is_directory=True)
            fake=root/'bin';fake.mkdir();log=root/'sbatch.json'
            (fake/'sbatch').write_text('#!/usr/bin/env python3\nimport json,sys\nfrom pathlib import Path\nPath('+repr(str(log))+').write_text(json.dumps(sys.argv[1:]))\nprint(999)\n');(fake/'sbatch').chmod(0o755)
            env=dict(os.environ,PATH=str(fake)+os.pathsep+os.environ['PATH'],WIGITS_QC_PYTHON=sys.executable,SLURM_JOB_ID='123')
            p=subprocess.run(['bash',str(ROOT/'workflow/run_managed_native.sh'),str(package),'SYNTHETIC'],env=env,text=True,capture_output=True)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertFalse(log.exists())
            self.assertEqual(json.loads((state/'stage_request.json').read_text())['status'],'REQUESTED')
            self.assertFalse((state/'head_job.txt').exists())

    def _standalone_aggregation(self,worker=None):
        import sys
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);workflow=root/'workflow';workflow.mkdir()
            config=root/'config.json';out=root/'qc';out.mkdir()
            policy=dict(project_root='/project/example/mohcc',scratch_root='/scratch/example/mohcc')
            if worker:policy['worker']=worker
            config.write_text(json.dumps(policy))
            (workflow/'case_laboratory_qc.py').write_text('import json;print(json.dumps(dict(manifest="manifest.json",run_directory='+repr(str(out))+')))')
            capture=root/'environment.json'
            (workflow/'run_laboratory_qc.sbatch').write_text('"$WIGITS_QC_PYTHON" - <<"CAPTURE"\nimport json,os\nfrom pathlib import Path\nPath('+repr(str(capture))+').write_text(json.dumps(dict(site=os.environ["WIGITS_SITE_ENV"],project=os.environ["WIGITS_PROJECT_ROOT"],scratch=os.environ["WIGITS_SCRATCH_ROOT"])))\nCAPTURE\n')
            env=dict(os.environ,WIGITS_WORKFLOW_DIR=str(workflow),WIGITS_QC_PYTHON=sys.executable)
            env.pop('WIGITS_SITE_ENV',None)
            proc=subprocess.run(['bash',str(ROOT/'workflow/run_data_management.sbatch'),'--aggregate',str(config),'RUN'],env=env,text=True,capture_output=True)
            self.assertEqual(proc.returncode,0,proc.stderr)
            result=json.loads(capture.read_text())
            self.assertEqual(result,dict(site=str(workflow/('conf/'+(worker or 'fir')+'_paths.env')),project='/project/example/mohcc',scratch='/scratch/example/mohcc'))

    def test_standalone_aggregation_binds_fir_without_inherited_site_environment(self):
        self._standalone_aggregation()

    def test_standalone_aggregation_binds_narval_without_inherited_site_environment(self):
        self._standalone_aggregation('narval')

    def test_returned_case_does_not_submit_another_return(self):
        with tempfile.TemporaryDirectory() as td:
            run=Path(td);d=run/'state/data_management';d.mkdir(parents=True);(d/'returned.json').write_text('{}')
            env=dict(os.environ,WIGITS_WORKFLOW_DIR=str(ROOT/'workflow'))
            p=subprocess.run(['bash',str(ROOT/'workflow/run_data_management.sbatch'),'--stage',str(run),'unused-config'],env=env,text=True,capture_output=True)
            self.assertEqual(p.returncode,0,p.stderr)

if __name__=='__main__':unittest.main()
