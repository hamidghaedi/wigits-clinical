"""Admission and custody checks for the Narval node-local spill route."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'workflow/prepare_rna_sort_storage.sh'


class LocalSpillTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.work = self.root/'work'; self.work.mkdir()
        self.local = self.root/'node'; self.local.mkdir()
        self.env = dict(os.environ, SLURM_TMPDIR=str(self.local))

    def run_helper(self, prefix='sample', required='1'):
        return subprocess.run(['bash', str(HELPER), prefix, required], cwd=self.work,
                              env=self.env, capture_output=True, text=True)

    def test_only_temp_prefix_is_redirected_final_bam_and_input_stay_shared(self):
        source=self.work/'Aligned.out.bam'; source.write_bytes(b'input')
        r=self.run_helper(); self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue((self.work/'sample').resolve().is_relative_to(self.local))
        self.assertFalse((self.work/'sample.bam').exists())
        self.assertEqual(source.read_bytes(),b'input')
        self.assertIn('final_output=shared_workdir',r.stdout)

    def test_insufficient_disk_fails_before_creating_temp_or_touching_input(self):
        r=self.run_helper(required=str(10**15))
        self.assertEqual(r.returncode,2)
        self.assertIn('no shared-work fallback',r.stderr)
        self.assertEqual(list(self.local.iterdir()),[])
        self.assertEqual(list(self.work.iterdir()),[])

    def test_missing_local_storage_does_not_fall_back_to_work(self):
        self.env.pop('SLURM_TMPDIR')
        self.assertNotEqual(self.run_helper().returncode,0)
        self.assertEqual(list(self.work.iterdir()),[])

    def test_unrelated_prefix_is_preserved(self):
        p=self.work/'sample'; p.mkdir(); (p/'keep').write_text('keep')
        self.assertEqual(self.run_helper().returncode,2)
        self.assertEqual((p/'keep').read_text(),'keep')

    def test_active_temp_link_cannot_be_replaced(self):
        self.assertEqual(self.run_helper().returncode,0)
        target=(self.work/'sample').resolve()
        self.assertEqual(self.run_helper().returncode,2)
        self.assertEqual((self.work/'sample').resolve(),target)

    def test_only_own_dangling_link_can_be_replaced_after_slurm_cleanup(self):
        self.assertEqual(self.run_helper().returncode,0)
        old=(self.work/'sample').resolve(); shutil.rmtree(old)
        self.assertEqual(self.run_helper().returncode,0)
        self.assertNotEqual((self.work/'sample').resolve(),old)

    def test_prefix_cannot_escape_the_work_directory(self):
        self.assertEqual(self.run_helper(prefix='../other').returncode,2)
        self.assertFalse((self.root/'other').exists())


class WholeLocalTests(LocalSpillTests):
    def test_whole_task_requires_local_cwd(self):
        r=subprocess.run(['bash',str(HELPER),'--whole-task','1',str(self.work)],cwd=self.work,env=self.env,capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0)
        task=self.local/'task';task.mkdir()
        r=subprocess.run(['bash',str(HELPER),'--whole-task','1',str(task)],cwd=self.work,env=self.env,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn('final_output=node_local',r.stdout)
        r=subprocess.run(['bash',str(HELPER),'--whole-task',str(10**15),str(task)],cwd=self.work,env=self.env,capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0)

    def test_current_profile_admits_combined_storage_without_shared_fallback(self):
        s=(ROOT/'workflow/conf/narval_rna_sort_storage.config').read_text()
        self.assertIn("scratch = '$SLURM_TMPDIR'",s)
        self.assertIn('0.22d * gib + 32d',s)
        self.assertIn('requiredGiB > 760',s)
        self.assertIn('--tmp=',s)
        self.assertIn('--whole-task',s)
        self.assertIn("stageOutMode = 'rsync'",s)


if __name__ == '__main__': unittest.main()
