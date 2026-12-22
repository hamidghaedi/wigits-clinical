import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fir_recovery', ROOT/'workflow/fir_alignment_recovery.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class FirRecoveryTests(unittest.TestCase):
    def test_conservative_policy_and_literal_fir_exclusions(self):
        p = m.policy()
        self.assertEqual(p['star_min_hours'], 12)
        self.assertEqual(p['retry_multiplier'], 1.5)
        self.assertEqual(p['max_retries'], 1)
        self.assertEqual(m.policy(16, 'fc30622,fc30622,fc30628')['exclude_nodes'], 'fc30622,fc30628')
        for hours in (0, 113):
            with self.assertRaises(ValueError): m.policy(hours)
        for nodes in ('', 'frnt130', 'fc30622;true', 'fc30622,'):
            with self.assertRaises(ValueError): m.policy(exclude_nodes=nodes)

    def test_unknown_exit_requires_exact_infrastructure_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work/'.wigits-slurm-job-id').write_text('123\n')
            for state in ['TIMEOUT', 'NODE_FAIL', 'BOOT_FAIL', 'PREEMPTED',
                          'CANCELLED by 1000', 'COMPLETED', 'OUT_OF_MEMORY', 'FAILED', 'RUNNING']:
                def query(command, **kwargs):
                    self.assertEqual(command, ['sacct','-n','-P','-X','-j','123','--format=JobIDRaw,State,ExitCode'])
                    self.assertLessEqual(kwargs['timeout'], 20)
                    return subprocess.CompletedProcess(command, 0, f'123|{state}|0:0\n123.batch|TIMEOUT|0:9\n')
                result = m.classify(2147483647, work, query)
                self.assertEqual(result['strategy'], 'retry' if state.split()[0] in m.RETRY_STATES else 'finish')
                self.assertTrue((work/'.wigits-recovery-decision.json').is_file())

    def test_missing_or_unconfirmed_accounting_never_retries_unknown_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            self.assertEqual(m.classify(None, work)['strategy'], 'finish')
            (work/'.wigits-slurm-job-id').write_text('123\n')
            for text in ['', '999|TIMEOUT|0:0\n', '123.batch|TIMEOUT|0:9\n',
                         '123|TIMEOUT|0:0\n123|NODE_FAIL|0:0\n']:
                query = lambda *a, **k: subprocess.CompletedProcess(a, 0, text)
                self.assertEqual(m.classify(None, work, query)['strategy'], 'finish')
            def slow(*a, **k): raise subprocess.TimeoutExpired('sacct', 20)
            self.assertEqual(m.classify(None, work, slow)['strategy'], 'finish')
            (work/'.wigits-slurm-job-id').write_text('123; false')
            self.assertEqual(m.classify(None, work, slow)['strategy'], 'finish')

    def test_native_retry_exits_remain_bounded_by_nextflow_not_a_new_scheduler(self):
        with tempfile.TemporaryDirectory() as tmp:
            def forbidden(*a, **k): raise AssertionError('No scheduler query required')
            for code in [104, 130, 137, 140, 145, 175, 177]:
                self.assertEqual(m.classify(code, tmp, forbidden)['strategy'], 'retry')
            for code in [0, 1, 2, 127, 178, 222]:
                self.assertEqual(m.classify(code, tmp, forbidden)['strategy'], 'finish')


if __name__ == '__main__': unittest.main()
