import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('fir_qc_memory',ROOT/'workflow/fir_qc_memory.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class FirQcMemoryTests(unittest.TestCase):
    def test_only_exact_scheduler_oom_retries_and_keeps_peak_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'.wigits-qc-slurm-job-id').write_text('9092675\n')
            for state in ['OUT_OF_MEMORY','FAILED','TIMEOUT','CANCELLED by 1','RUNNING','COMPLETED','NODE_FAIL']:
                def query(command,**kwargs):
                    self.assertEqual(command,['sacct','-n','-P','-j','9092675','--format=JobIDRaw,State,ExitCode,MaxRSS,ReqMem'])
                    self.assertEqual(kwargs['timeout'],20)
                    return subprocess.CompletedProcess(command,0,f'9092675|{state}|0:125||256G\n9092675.batch|{state}|0:125|100655636K|\n')
                result=m.classify(p,1,256,255,query)
                self.assertEqual(result['strategy'],'retry' if state=='OUT_OF_MEMORY' else 'finish')
                self.assertEqual(result['accounting'][-1][3],'100655636K')
                self.assertTrue((p/'.wigits-qc-failure.json').is_file())

    def test_ceiling_and_one_retry_are_enforced_without_query(self):
        def forbidden(*a,**k):raise AssertionError('No accounting needed')
        with tempfile.TemporaryDirectory() as td:
            for attempt,ram,code in [(2,256,255),(1,512,255),(1,256,0)]:
                self.assertEqual(m.classify(td,attempt,ram,code,forbidden)['strategy'],'finish')

    def test_missing_ambiguous_or_failed_accounting_never_retries_exit255(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            self.assertEqual(m.classify(p,1,256,255)['strategy'],'finish')
            (p/'.wigits-qc-slurm-job-id').write_text('123\n')
            for text in ['', '999|OUT_OF_MEMORY|0:125||256G\n', '123.batch|OUT_OF_MEMORY|0:125|10G|\n',
                         '123|OUT_OF_MEMORY|0:125||256G\n123|OUT_OF_MEMORY|0:125||256G\n']:
                query=lambda *a,**k:subprocess.CompletedProcess(a,0,text)
                self.assertEqual(m.classify(p,1,256,255,query)['strategy'],'finish')
            def timeout(*a,**k):raise subprocess.TimeoutExpired('sacct',20)
            self.assertEqual(m.classify(p,1,256,255,timeout)['strategy'],'finish')
            (p/'.wigits-qc-slurm-job-id').write_text('123; false')
            self.assertEqual(m.classify(p,1,256,255,timeout)['strategy'],'finish')

if __name__=='__main__':unittest.main()
