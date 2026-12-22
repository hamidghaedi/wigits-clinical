"""A current entry must preserve frozen native work and finalize only on success."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import shutil

ROOT=Path(__file__).resolve().parents[1]

class LegacyResumeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.run=self.root/'original';self.package=self.run/'package';self.old=self.root/'old/workflow';self.runtime=self.root/'latest/workflow'
        self.package.mkdir(parents=True);self.old.mkdir(parents=True);self.runtime.mkdir(parents=True)
        (self.old/'conf').mkdir();(self.old/'conf/rna_duplicate_marking.config').touch()
        (self.package/'workflow').symlink_to(self.old);(self.package/'samplesheet.csv').write_text('original-manifest\n')
        (self.package/'optional_extensions.json').write_text(json.dumps(dict(cases=[dict(options=dict(blood_ch=False),laboratory={})])))
        self.log=self.root/'calls.jsonl'
        record='import json,os,sys\nfrom pathlib import Path\nwith Path(os.environ["CALLS"]).open("a") as f:f.write(json.dumps(sys.argv[1:])+"\\n")\n'
        (self.old/'build_input_resources.py').write_text(record)
        for name,mode,code in [('run_oncoanalyser_frontenac.sh','native','NATIVE_EXIT'),('run_optional_extensions.sh','optional','OPTIONAL_EXIT')]:
            (self.old/name).write_text('python3 - '+mode+' "$@" <<\'PY\'\n'+record+'PY\nexit "${'+code+':-0}"\n')
        (self.runtime/'managed_native.py').write_text(record)
        (self.runtime/'run_data_management.sbatch').write_text('python3 - storage "$@" <<\'PY\'\n'+record+'PY\n')
        (self.package/'site.env').write_text('ONCO_SOURCE_DIR=/original/native/source\nNEXTFLOW_MODULE=fake\nAPPTAINER_MODULE=fake\n')
        self.policy=self.root/'policy.json';self.policy.write_text('{}')
        self.keep=self.run/'work/completed/normal.redux.bam';self.keep.parent.mkdir(parents=True);self.keep.write_bytes(b'completed-bam-must-stay')
        self.env={k:v for k,v in os.environ.items() if not k.startswith(('WIGITS_','SLURM_')) and k!='BASH_ENV'}
        self.env.update(CALLS=str(self.log),WIGITS_RUNTIME_WORKFLOW=str(self.runtime),WIGITS_RESUME_STORAGE_POLICY=str(self.policy),WIGITS_QC_PYTHON=sys.executable)

    def execute(self,**values):
        env=dict(self.env,**values)
        wrapper='source() { if [[ "$1" != /cvmfs/soft.computecanada.ca/config/profile/bash.sh ]]; then builtin source "$@"; fi; }; module() { :; }; export -f source module; exec bash "$@"'
        result=subprocess.run(['bash','-c',wrapper,'test',str(ROOT/'workflow/run_full_native.sbatch'),str(self.package),'ORIGINAL'],env=env,capture_output=True,text=True)
        calls=[json.loads(line) for line in self.log.read_text().splitlines()]
        return result,calls

    def test_latest_entry_uses_original_science_then_current_storage(self):
        before={str(p):p.read_bytes() for p in self.package.rglob('*') if p.is_file()}
        result,calls=self.execute();self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual([row[0] for row in calls],['--samplesheet','native','optional','native-complete','complete','storage'])
        self.assertEqual(calls[1][2],str(self.package/'samplesheet.csv'))
        self.assertEqual(calls[-1][1:3],['--existing',str(self.run)])
        self.assertEqual(self.keep.read_bytes(),b'completed-bam-must-stay')
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.package.rglob('*') if p.is_file()})

    def test_native_failure_cannot_finalize_or_start_storage(self):
        result,calls=self.execute(NATIVE_EXIT='1');self.assertEqual(result.returncode,1)
        self.assertEqual([r[0] for r in calls],['--samplesheet','native'])
        self.assertTrue(self.keep.exists())

    def test_selected_extension_failure_cannot_finalize_or_start_storage(self):
        result,calls=self.execute(OPTIONAL_EXIT='1');self.assertEqual(result.returncode,1)
        self.assertEqual([r[0] for r in calls],['--samplesheet','native','optional'])
        self.assertTrue(self.keep.exists())

    def test_storage_retry_after_input_retirement_does_not_reenter_science(self):
        st=self.run/'state/data_management';st.mkdir(parents=True);(st/'analysis_completed.json').write_text('{"status":"COMPLETED"}')
        (self.package/'samplesheet.csv').unlink()  # Scientific intake must not be invoked.
        result,calls=self.execute();self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual([row[0] for row in calls],['storage']);self.assertTrue(self.keep.exists())

    def test_native_runtime_override_preserves_old_package_and_previous_head(self):
        (self.package/'site.env').write_text(f'RUN_ROOT="{self.root}"\nWIGITS_RUN_ID=original\nWIGITS_WORKFLOW_DIR="{self.old}"\nSLURM_ACCOUNT_CPU=fake\nexport WIGITS_QC_PYTHON="{sys.executable}" WIGITS_EXTENSIONS_CONFIG="{self.package}/optional_extensions.json"\n')
        (self.runtime/'run_full_native.sbatch').touch()
        (self.runtime/'fir_data_management.py').write_text('import json,sys\nfrom pathlib import Path\nPath('+repr(str(self.root/'watch.json'))+').write_text(json.dumps(sys.argv[1:]))\nprint("{}")\n')
        site=self.root/'site_profile.json';site.write_text('{}');self.policy.write_text(json.dumps(dict(site_config=str(site),worker='fir')))
        state=self.run/'state';state.mkdir();(state/'head_job.txt').write_text('100\n')
        commands=self.root/'bin';commands.mkdir()
        (commands/'squeue').write_text('#!/bin/sh\nexit 0\n');(commands/'squeue').chmod(0o700)
        (commands/'sbatch').write_text('#!/usr/bin/env python3\nimport json,os,sys\nopen(os.environ["CAPTURE"],"w").write(json.dumps(dict(argv=sys.argv[1:],runtime=os.environ.get("WIGITS_RUNTIME_WORKFLOW"),policy=os.environ.get("WIGITS_RESUME_STORAGE_POLICY"))))\nprint(200)\n');(commands/'sbatch').chmod(0o700)
        env=dict(self.env,PATH=str(commands)+os.pathsep+self.env['PATH'],CAPTURE=str(self.root/'submit.json'))
        before=(self.package/'site.env').read_bytes()
        result=subprocess.run(['bash',str(ROOT/'workflow/run_native_fir.sh'),'--resume','--run-dir',str(self.run),'--workflow-dir',str(self.runtime),'--storage-policy',str(self.policy),'--dependency','afterok:99'],env=env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        submitted=json.loads((self.root/'submit.json').read_text());self.assertIn(str(self.runtime/'run_full_native.sbatch'),submitted['argv'])
        self.assertEqual(submitted['runtime'],str(self.runtime));self.assertTrue(submitted['policy'])
        self.assertEqual((state/'attempts/100/head_job.txt').read_text(),'100\n')
        self.assertEqual(before,(self.package/'site.env').read_bytes());self.assertEqual((self.package/'workflow').resolve(),self.old)
        self.assertEqual(json.loads((self.root/'watch.json').read_text())[-2:],['--analysis-job','200'])

    def test_fir_recovery_preserves_package_and_explicitly_binds_head_and_tasks(self):
        (self.runtime/'conf').mkdir()
        (self.runtime/'conf/fir_alignment_recovery.config').touch()
        shutil.copyfile(ROOT/'workflow/fir_alignment_recovery.py',self.runtime/'fir_alignment_recovery.py')
        (self.runtime/'run_full_native.sbatch').touch()
        site=f'RUN_ROOT="{self.root}"\nWIGITS_RUN_ID=original\nWIGITS_WORKFLOW_DIR="{self.old}"\nSLURM_ACCOUNT_CPU=fake\nWIGITS_SITE_CONFIG="{self.old}/conf/fir.config"\nWIGITS_SLURM_EXCLUDE_NODES=fc30001\nexport WIGITS_EXTENSIONS_CONFIG="{self.package}/optional_extensions.json"\n'
        (self.package/'site.env').write_text(site)
        state=self.run/'state';state.mkdir();(state/'head_job.txt').write_text('100\n')
        commands=self.root/'bin';commands.mkdir()
        for name,body in [('squeue','#!/bin/sh\nexit 0\n'),('sbatch','#!/usr/bin/env python3\nimport json,os,sys\nopen(os.environ["CAPTURE"],"w").write(json.dumps(dict(argv=sys.argv[1:],site=os.environ.get("WIGITS_FIR_RECOVERY_SITE"),floor=os.environ.get("WIGITS_FIR_RECOVERY_STAR_MIN_HOURS"))))\nprint(200)\n')]:
            (commands/name).write_text(body);(commands/name).chmod(0o700)
        env=dict(self.env,PATH=str(commands)+os.pathsep+self.env['PATH'],CAPTURE=str(self.root/'submit.json'))
        command=['bash',str(ROOT/'workflow/run_native_fir.sh'),'--resume','--run-dir',str(self.run),'--workflow-dir',str(self.runtime),'--fir-recovery','--star-min-hours','16']
        result=subprocess.run(command,env=env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        submitted=json.loads((self.root/'submit.json').read_text())
        self.assertIn('--exclude=fc30001,fc30622,fc30628',submitted['argv'])
        self.assertIn(str(self.runtime/'conf/fir_alignment_recovery.config'),submitted['argv'])
        self.assertEqual((submitted['site'],submitted['floor']),('fir','16'))
        self.assertEqual((self.package/'site.env').read_text(),site)
        self.assertEqual((self.package/'workflow').resolve(),self.old)
        self.assertEqual(self.keep.read_bytes(),b'completed-bam-must-stay')
        self.assertEqual((state/'attempts/100/head_job.txt').read_text(),'100\n')
        self.assertEqual(len(list(state.glob('fir_alignment_policy-*.json'))),1)

    def test_fir_recovery_rejects_other_site_before_scheduler_submission(self):
        (self.package/'site.env').write_text('WIGITS_SITE_CONFIG=/release/conf/narval.config\n')
        result=subprocess.run(['bash',str(ROOT/'workflow/run_native_fir.sh'),'--resume','--run-dir',str(self.run),'--workflow-dir',str(self.runtime),'--fir-recovery'],env=self.env,capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertIn('cannot run on another site',result.stderr)

    def test_fir_new_optional_execution_uses_current_metadata_and_persists_source(self):
        record='import json,os,sys\nfrom pathlib import Path\nwith Path(os.environ["CALLS"]).open("a") as f:f.write(json.dumps(sys.argv[1:])+"\\n")\n'
        (self.runtime/'run_optional_extensions.sh').write_text('python3 - current-optional "$@" <<\'PY\'\n'+record+'PY\n')
        result,calls=self.execute(WIGITS_FIR_RECOVERY_SITE='fir')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual([r[0] for r in calls],['--samplesheet','native','current-optional','native-complete','complete','storage'])
        choice=self.run/'state/optional_execution_workflow.txt'
        self.assertEqual(choice.read_text().strip(),str(self.runtime))
        self.assertIn(str(self.runtime/'conf/fir_recovery_placement.config'),calls[2])
        (self.run/'extensions/.nextflow/cache').mkdir(parents=True)
        self.log.unlink()
        result,calls=self.execute(WIGITS_FIR_RECOVERY_SITE='fir')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(calls[2][0],'current-optional')
        self.assertEqual(self.keep.read_bytes(),b'completed-bam-must-stay')

    def test_fir_existing_optional_cache_keeps_its_original_execution_source(self):
        (self.run/'extensions/.nextflow/cache').mkdir(parents=True)
        result,calls=self.execute(WIGITS_FIR_RECOVERY_SITE='fir')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(calls[2][0],'optional')
        self.assertEqual((self.run/'state/optional_execution_workflow.txt').read_text().strip(),str(self.package/'workflow'))

if __name__=='__main__':unittest.main()
