import csv
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'workflow'))
spec=importlib.util.spec_from_file_location('cleanup_under_test',ROOT/'workflow/cleanup_completed_run.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


class AlignmentCleanup(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.run=Path(self.tmp.name)/'run';self.run.mkdir()
        self.case='TEST';self.sid='TEST-RNA'
        self.save('package/case_manifest.json',dict(case_id=self.case,analysis_id='analysis',run_directory=str(self.run),runnable_libraries=dict(rna=dict(sample_submitter_id=self.sid)),files=[dict(sample_id=self.sid,run_id='acquisition')]))
        self.save('state/native_workflow_completed.json',dict(status='COMPLETED',native_exit=0,run_id='analysis'))
        self.final=self.file('results/TEST/alignments/TEST-RNA/final.bam',b'final')
        self.index=self.file('results/TEST/alignments/TEST-RNA/final.bam.bai',b'index')
        self.raw=self.file('inputs/reads.fastq.gz',b'raw')
        self.bam=self.file('work/aa/123456789/Aligned.out.bam',b'unsorted')
        self.file('work/aa/123456789/.exitcode',b'0')
        self.file('work/aa/123456789/Log.final.out',b'qc')
        self.file('work/aa/123456789/versions.yml',b'versions')
        self.file('work/aa/123456789/.command.sh',b'STAR')
        self.trace=self.file('results/pipeline_info/execution_trace_test.txt',b'')
        self.trace.write_text('hash\tname\tstatus\texit\naa/123456\tNFCORE_ONCOANALYSER:WGTS:READ_ALIGNMENT_RNA:STAR_ALIGN (TEST)\tCOMPLETED\t0\n')
        self.image=self.file('image.img',b'fixture')
        self.file('state/head_job.txt',b'123')
        self.idle=patch.object(m.subprocess,'check_output',return_value='')
        self.idle.start();self.addCleanup(self.idle.stop)

    def file(self,name,data):
        p=self.run/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return p

    def save(self,name,data):return self.file(name,(json.dumps(data)+'\n').encode())

    def apply(self):
        with patch.object(m.subprocess,'run') as call:
            result=m.alignment_intermediates(self.run,True,self.image)
            self.assertIn('quickcheck',call.call_args[0][0])
        return result

    def test_preview_is_read_only(self):
        plan=m.alignment_intermediates(self.run)
        self.assertEqual([x['path'] for x in plan['files']],[str(self.bam)])
        self.assertTrue(self.bam.exists());self.assertFalse((self.run/'state/data_management').exists())

    def test_only_intermediates_retired_with_restart_and_cache_boundary(self):
        result=self.apply();self.assertEqual(result['files'],1)
        self.assertFalse(self.bam.exists())
        for p in [self.final,self.index,self.raw,self.bam.parent/'Log.final.out',self.bam.parent/'.command.sh',self.bam.parent/'versions.yml']:
            self.assertTrue(p.exists(),str(p))
        cp=self.run/'state/data_management/restart.csv'
        self.assertTrue(cp.is_file());self.assertIn(str(self.final),cp.read_text())
        self.assertEqual(json.loads((self.run/'state/retired_work_intermediates.json').read_text())['status'],'COMPLETE')
        self.assertEqual(self.apply()['files'],0)

    def test_missing_final_index_blocks_all_deletion(self):
        self.index.unlink()
        with self.assertRaises(ValueError):self.apply()
        self.assertTrue(self.bam.exists())

    def test_failed_native_blocks_cleanup(self):
        self.save('state/native_workflow_completed.json',dict(status='FAILED',native_exit=1,run_id='analysis'))
        with self.assertRaises(ValueError):self.apply()
        self.assertTrue(self.bam.exists())

    def test_held_cases_and_failed_optional_are_protected(self):
        with self.assertRaises(ValueError):m.alignment_intermediates(self.run,held=True)
        self.save('package/optional_extensions.json',{})
        self.save('extensions/state/status.json',dict(cases=[dict(case_id='TEST',blood_ch=dict(status='COMPLETED'),rna_neoantigens=dict(status='FAILED'))]))
        with self.assertRaises(ValueError):self.apply()
        self.assertTrue(self.bam.exists())

    def test_symlinked_final_is_not_a_checkpoint(self):
        self.final.unlink();self.final.symlink_to(self.bam)
        with self.assertRaises(ValueError):self.apply()
        self.assertTrue(self.bam.exists())

    def test_final_hardlink_is_never_a_deletion_candidate(self):
        self.bam.unlink();os.link(self.final,self.bam)
        self.assertEqual(m.alignment_intermediates(self.run)['files'],[])
        self.assertTrue(self.bam.exists())

    def test_linked_work_directory_is_rejected(self):
        work=self.run/'work';work.rename(self.run/'other');work.symlink_to(self.run/'other')
        with self.assertRaises(ValueError):self.apply()

    def test_quickcheck_failure_retains_all_intermediates(self):
        import subprocess
        with patch.object(m.subprocess,'run',side_effect=subprocess.CalledProcessError(1,'quickcheck')):
            with self.assertRaises(subprocess.CalledProcessError):m.alignment_intermediates(self.run,True,self.image)
        self.assertTrue(self.bam.exists());self.assertFalse((self.run/'state/retired_work_intermediates.json').exists())

    def test_failed_producer_is_not_retired(self):
        self.trace.write_text(self.trace.read_text().replace('COMPLETED\t0','FAILED\t140'))
        self.assertEqual(m.alignment_intermediates(self.run)['files'],[])

    def test_changed_file_is_rejected_before_unlink(self):
        def changed(*args,**kwargs):self.bam.write_bytes(b'changed')
        with patch.object(m.subprocess,'run',side_effect=changed):
            with self.assertRaises(ValueError):m.alignment_intermediates(self.run,True,self.image)
        self.assertTrue(self.bam.exists())

    def test_scope_does_not_sweep_other_bulk(self):
        held=self.file('work/bb/abcdef999/other.bam',b'held')
        link=self.bam.parent/'reference.bam';link.symlink_to(held)
        self.apply();self.assertTrue(held.exists());self.assertTrue(link.is_symlink())

    def test_active_head_or_child_blocks_cleanup(self):
        for reply in ['123|RUNNING|/other\n','456|RUNNING|'+str(self.bam.parent)+'\n']:
            with patch.object(m.subprocess,'check_output',return_value=reply):
                with self.assertRaises(ValueError):self.apply()
            self.assertTrue(self.bam.exists())

    def test_queue_failure_is_not_assumed_idle(self):
        import subprocess
        with patch.object(m.subprocess,'check_output',side_effect=subprocess.CalledProcessError(1,'squeue')):
            with self.assertRaises(subprocess.CalledProcessError):self.apply()
        self.assertTrue(self.bam.exists())

    def test_internal_hook_requires_matching_actual_controller(self):
        with patch.dict(os.environ,SLURM_JOB_ID='999'):
            with self.assertRaises(ValueError):m.ensure_idle(self.run,'123')
        with patch.dict(os.environ,SLURM_JOB_ID='123'),patch.object(m.subprocess,'check_output',return_value='123|RUNNING|'+str(self.run)+'\n'):
            m.ensure_idle(self.run,'123')


if __name__=='__main__':unittest.main()
