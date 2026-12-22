import copy
from decimal import Decimal, localcontext
from fractions import Fraction
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
from chip_review_table import upper_tail
import ch_review_recovery as recovery
from ch_review_fixture import fixture


class BinomialTailTests(unittest.TestCase):
    def test_matches_independent_direct_distribution(self):
        with localcontext() as context:
            context.prec=70
            for n in (1,5,20,50):
                for q in (0.01,0.1,0.5,0.9,0.99):
                    d=Decimal(str(q))
                    for k in range(n+1):
                        expected=float(sum(Decimal(math.comb(n,i))*d**i*(1-d)**(n-i) for i in range(k,n+1)))
                        self.assertTrue(math.isclose(upper_tail(k,n,q),expected,rel_tol=2e-12,abs_tol=1e-15),(k,n,q))

    def test_high_depth_central_probability_without_integer_overflow(self):
        expected=.5+.5*float(Fraction(math.comb(10000,5000),2**10000))
        self.assertAlmostEqual(upper_tail(5000,10000,.5),expected,places=10)

    def test_rare_tail_remains_positive_without_cdf_cancellation(self):
        n,k=2000,400
        with localcontext() as context:
            context.prec=100; q=Decimal('.1')
            expected=float(sum(Decimal(math.comb(n,i))*q**i*(1-q)**(n-i) for i in range(k,n+1)))
        result=upper_tail(k,n,.1)
        self.assertGreater(result,0)
        self.assertTrue(math.isclose(result,expected,rel_tol=5e-11))

    def test_boundary_and_missing_depth(self):
        self.assertEqual(upper_tail(0,0,.5),'')
        for q in (0,.5,1): self.assertEqual(upper_tail(0,10,q),1)
        self.assertEqual(upper_tail(1,10,0),0); self.assertEqual(upper_tail(10,10,1),1)
        self.assertEqual(upper_tail(11,10,1),0)
        with self.assertRaises(ValueError):upper_tail(1,10,1.1)


class ChReviewRecoveryTests(unittest.TestCase):
    def test_pure_review_and_adoption_preserve_completed_calling_and_rna(self):
        with tempfile.TemporaryDirectory() as temporary:
            f=fixture(temporary);source=f['source'];old={p:p.read_bytes() for p in source.rglob('*') if p.is_file()}
            rna=f['run']/'extensions/results'/f['case']/'rna_neoantigens/status.json';before=rna.read_bytes()
            plan=recovery.review_plan(f['plan'],source)
            out=f['recovery']/'results'/f['case']/'blood_ch'
            with patch('subprocess.run',side_effect=AssertionError('No callers or native/RNA processes allowed')):
                recovery.run_review(plan,source,f['purity'],out)
            self.assertEqual(recovery.load(out/'status.json')['variants_reviewed'],1)
            self.assertFalse(recovery.load(out/'status.json')['callers_rerun'])
            recovery.write_json(f['recovery']/'state/plan.json',plan)
            result=recovery.adopt(f['run'],f['recovery'])
            self.assertEqual(result['status'],'COMPLETED');self.assertEqual(before,rna.read_bytes())
            aggregate=recovery.load(f['run']/'extensions/state/status.json')['cases'][0]
            self.assertEqual(aggregate['blood_ch']['status'],'COMPLETED');self.assertEqual(aggregate['rna_neoantigens']['status'],'COMPLETED')
            self.assertEqual(recovery.adopt(f['run'],f['recovery']),result)
            for p,data in old.items():self.assertEqual(p.read_bytes(),data)

    def test_mismatch_and_nonblood_normal_are_rejected_before_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            f=fixture(temporary);config=copy.deepcopy(f['plan']);config['cases'][0]['normal_sample']='UNRELATED'
            with self.assertRaisesRegex(ValueError,'identity'): recovery.review_plan(config,f['source'])
            config=copy.deepcopy(f['plan']);config['cases'][0]['laboratory']['normal_specimen_type']='Tissue'
            with self.assertRaisesRegex(ValueError,'blood normal'): recovery.review_plan(config,f['source'])

    def test_review_source_is_not_accepted_as_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            f=fixture(temporary)
            with self.assertRaisesRegex(ValueError,'separate'):
                recovery.run_review(f['plan'],f['source'],f['purity'],f['source'])

    def test_incomplete_review_cannot_publish_completion(self):
        with tempfile.TemporaryDirectory() as temporary:
            f=fixture(temporary);recovery.write_json(f['recovery']/'state/plan.json',f['plan'])
            recovery.write_json(f['recovery']/'results'/f['case']/'blood_ch/status.json',dict(status='FAILED',case_id=f['case']))
            with self.assertRaisesRegex(ValueError,'Completed CH'): recovery.adopt(f['run'],f['recovery'])
            self.assertFalse((f['run']/'extensions/results'/f['case']/'blood_ch').exists())

class ChReviewLauncherTests(unittest.TestCase):
    def test_only_recovery_head_is_submitted_with_selected_source(self):
        import os
        import subprocess
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);f=fixture(root)
            workflow=root/'native-intake-vTEST/workflow';workflow.mkdir(parents=True)
            (f['run']/'package/site.env').write_text('SLURM_ACCOUNT_CPU=synthetic\nWIGITS_WORKFLOW_DIR=/frozen/old/workflow\n')
            (f['run']/'state/head_job.txt').write_text('1000\n')
            commands=root/'bin';commands.mkdir()
            (commands/'squeue').write_text('#!/bin/sh\nexit 0\n');(commands/'squeue').chmod(0o755)
            (commands/'sbatch').write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$CAPTURE"\necho 9000\n');(commands/'sbatch').chmod(0o755)
            env={k:v for k,v in os.environ.items() if not k.startswith(('WIGITS_','SBATCH_')) and k!='BASH_ENV'}
            env.update(PATH=str(commands)+os.pathsep+env['PATH'],CAPTURE=str(root/'captured'))
            launcher=Path(__file__).resolve().parents[1]/'workflow/run_native_fir.sh'
            result=subprocess.run(['bash',str(launcher),'--entry','ch-review','--run-dir',str(f['run']),
                '--workflow-dir',str(workflow),'--existing-ch',str(f['source'])],env=env,text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            args=(root/'captured').read_text().splitlines()
            self.assertIn('--time=04:00:00',args);self.assertIn(str(workflow/'run_optional_recovery.sbatch'),args)
            self.assertIn('ch-review',args);self.assertIn(str(f['source']),args)
            self.assertFalse(any('run_full_native' in a for a in args))
            self.assertEqual((f['run']/'state/head_job.txt').read_text(),'1000\n')
            self.assertEqual((f['run']/'extensions/recovery/native-intake-vTEST/ch-review/state/head_job.txt').read_text(),'9000\n')
