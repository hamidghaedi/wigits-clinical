"""Slow CLI startup must not be mistaken for invalid authentication."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import fir_data_management as dm


class GlobusTimeoutTests(unittest.TestCase):
    cfg=dict(globus='/existing/globus',fir_collection='FIR',nearline_root='/nearline',rc2_collection='RC2',rc2_alignment_root='/alignments')

    def slow_identity(self,args,**kwargs):
        if kwargs['timeout']<94:raise subprocess.TimeoutExpired(args,kwargs['timeout'])
        return subprocess.CompletedProcess(args,0,stdout='{"type":"dir"}')

    def test_default_handles_observed_94_second_startup_and_root_access(self):
        with patch.object(dm.shutil,'which',return_value=self.cfg['globus']),patch.object(dm.subprocess,'run',side_effect=self.slow_identity) as run:
            result=dm.preflight(self.cfg)
        self.assertEqual(result['status'],'READY');self.assertEqual(result['globus_timeout_seconds'],300)
        self.assertEqual([c.args[0][1] for c in run.call_args_list],['whoami','stat','stat'])
        self.assertTrue(all(c.kwargs['timeout']==300 for c in run.call_args_list))

    def test_explicit_policy_controls_preflight_and_transfer_client(self):
        with patch.object(dm.shutil,'which',return_value=self.cfg['globus']),patch.object(dm.subprocess,'run',side_effect=self.slow_identity) as run:
            result=dm.preflight(dict(self.cfg,globus_timeout_seconds=420))
            dm.Globus(self.cfg['globus'],timeout=420).call('task','show','saved-task')
        self.assertEqual(result['globus_timeout_seconds'],420)
        self.assertTrue(all(c.kwargs['timeout']==420 for c in run.call_args_list))

    def test_old_60_second_limit_reproduces_failure_without_transfer(self):
        with patch.object(dm.shutil,'which',return_value=self.cfg['globus']),patch.object(dm.subprocess,'run',side_effect=self.slow_identity) as run:
            with self.assertRaisesRegex(ValueError,'did not answer within 60 seconds'):
                dm.preflight(dict(self.cfg,globus_timeout_seconds=60))
        self.assertEqual(run.call_count,1)

    def test_actual_authentication_failure_is_not_ignored_or_retried(self):
        with patch.object(dm.shutil,'which',return_value=self.cfg['globus']),patch.object(dm.subprocess,'run',side_effect=subprocess.CalledProcessError(1,['globus'],stderr='invalid credentials')) as run:
            with self.assertRaises(subprocess.CalledProcessError):dm.preflight(self.cfg)
        self.assertEqual(run.call_count,1)


if __name__=='__main__':unittest.main()
