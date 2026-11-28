import json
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

    def test_invalid_or_duplicate_module_is_rejected(self):
        for modules in [['made_up'],['bam_stat','bam_stat']]:
            with self.assertRaisesRegex(ValueError,'RSeQC modules'):
                rna.resources(dict(project_root='/p',rna_qc=dict(rseqc_modules=modules)))


if __name__=='__main__':unittest.main()
