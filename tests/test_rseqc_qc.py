import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import rseqc_qc as rseqc
import rna_laboratory_qc as rna
import fir_data_management as dm


class RseqcTests(unittest.TestCase):
    def test_default_modules_match_documented_nfcore_set(self):
        self.assertEqual(set(rseqc.MODULES),{'bam_stat','inner_distance','infer_experiment','junction_annotation','junction_saturation','read_distribution','read_duplication'})
        for name in rseqc.MODULES:
            command=rseqc.command(name,'source.bam','genes.bed','sample')
            self.assertEqual(command[0],name+'.py')
            self.assertEqual('-r' in command,name not in ('bam_stat','read_duplication'))
            self.assertEqual('-o' in command,name in ('inner_distance','junction_annotation','junction_saturation','read_duplication'))

    def test_allowances_scale_memory_and_walltime_without_wasted_cores(self):
        for module in rseqc.MODULES:
            small=rseqc.allowance(module,1);large=rseqc.allowance(module,100)
            self.assertEqual(large['cpus'],1)
            self.assertGreater(large['minutes'],small['minutes'])
            self.assertGreaterEqual(large['memory_gib'],small['memory_gib'])
        self.assertGreater(rseqc.allowance('read_duplication',100)['memory_gib'],rna.allowance('infer_experiment',100)['memory_gib'])

    def test_retirement_rejects_old_receipt_missing_new_requested_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);dm.save(run/'package/case_manifest.json',dict(runnable_libraries={'rna':{}}))
            dm.save(dm.state(run)/'rna_qc_retained.json',dict(status='COMPLETE'))
            cfg=dict(require_rna_qc=True,rna_qc=dict(rseqc_enabled=True,rseqc_modules=['read_distribution']))
            with self.assertRaisesRegex(ValueError,'Configured RSeQC'):dm.require_rna_qc(run,cfg)
            dm.save(dm.state(run)/'rna_qc_retained.json',dict(status='COMPLETE',rseqc_modules=['read_distribution']))
            dm.require_rna_qc(run,cfg)

    def test_external_failure_does_not_write_completion_receipt(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            with patch('rseqc_qc.subprocess.run',side_effect=subprocess.CalledProcessError(1,['module'])):
                with self.assertRaises(subprocess.CalledProcessError):rseqc.run('bam_stat','input.bam','model.bed','S',tmp)
            self.assertFalse(list(Path(tmp).glob('*.json')))

    def test_upgrade_reuses_retained_raw_metrics_with_deleted_fastqs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);run=root/'run';sid='KQ0001-RNA'
            bam=root/'input.bam';bam.write_bytes(b'fixture');bai=root/'input.bam.bai';bai.write_bytes(b'index')
            dm.save(run/'package/case_manifest.json',dict(case_id='KQ0001',analysis_id='A1',phase='Phase_1',runnable_libraries={'rna':dict(sample_submitter_id=sid)},files=[dict(sample_id=sid,run_id='RUN_R',lane=1,mate=str(m),destination='/deleted/'+str(m)) for m in [1,2]]))
            star=root/'Log.final.out';star.write_text('Number of input reads | 10\n')
            md=root/'md.metrics';md.write_text('native')
            dm.save(dm.state(run)/'rna_qc.json',{'KQ0001':dict(star=str(star),markduplicates=str(md))})
            cache=root/'project/qc/rna_analyses/A1';(cache/'report/qc').mkdir(parents=True)
            raw=cache/'report/qc'/(sid+'_L001.fastp.json');raw.write_text('{}')
            dm.save(cache/'metrics.json',dict(status='COMPLETE',analysis_id='A1'))
            site=root/'site.json';dm.save(site,dict(lab_qc=dict(logo='/logo',css='/css')))
            with patch('rna_laboratory_qc.alignment',return_value=(bam,bai)):
                result=rna.case_input(run,dict(project_root=str(root/'project'),site_config=str(site)))
            m=dm.read(result['manifest']);sample=m['samples'][0]
            self.assertEqual(sample['fastqs'],[])
            self.assertEqual(sample['raw_qc_unavailable'],'')
            self.assertEqual(sample['saved_files'][raw.name],str(raw))
            self.assertEqual(set(sample['rseqc_to_run']),set(rseqc.MODULES))

    def test_standalone_existing_entry_does_not_enter_storage_or_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);capture=root/'arguments.json'
            (root/'run_case_rna_qc.sh').write_text('"'+sys.executable+'" -c '+"'import json,sys;from pathlib import Path;Path(sys.argv[1]).write_text(json.dumps(sys.argv[2:]))' "+str(capture)+' "$@"\n')
            env=dict(os.environ,WIGITS_WORKFLOW_DIR=str(root))
            script=Path(__file__).resolve().parents[1]/'workflow/run_rna_laboratory_qc.sbatch'
            result=subprocess.run(['bash',str(script),'--existing','/existing/run','/policy.json'],env=env,text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(capture.read_text()),['/existing/run','/policy.json','--allow-missing-fastq'])

    def test_invalid_or_duplicate_module_is_rejected(self):
        for modules in [['made_up'],['bam_stat','bam_stat']]:
            with self.assertRaisesRegex(ValueError,'RSeQC modules'):
                rna.resources(dict(project_root='/p',rna_qc=dict(rseqc_modules=modules)))


if __name__=='__main__':unittest.main()
