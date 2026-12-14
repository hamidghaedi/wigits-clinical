import copy
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fir_resources', ROOT/'workflow/build_input_resources.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class FirWalltimeTests(unittest.TestCase):
    def rows(self):
        return [dict(role=r, sample_id=r, read_pairs=None, input_bytes=n*1024**3)
                for r,n in [('normal',100),('tumor',240),('rna',60)]]

    def test_only_static_stage_and_redux_time_changes(self):
        rows=self.rows(); base=m.plan(rows); redux=m.redux_plan(rows)
        changed=copy.deepcopy(base); new_redux=copy.deepcopy(redux)
        m.apply_fir_walltimes(changed,new_redux)
        for name,value in base.items():
            actual=copy.deepcopy(changed[name])
            if not value.get('dynamic'):actual['time_hours']=value['time_hours']
            self.assertEqual(actual,value)
        for name,value in redux.items():
            actual=copy.deepcopy(new_redux[name]);actual['time_hours']=value['time_hours']
            self.assertEqual(actual,value)
        self.assertEqual(changed['ESVEE']['time_hours'],7)
        self.assertEqual(new_redux['normal']['time_hours'],4)
        self.assertEqual(new_redux['tumor']['time_hours'],5)

    def test_monotonic_inputs_retry_margin_and_reviewed_limits(self):
        for stage in m.FIR_WALLTIMES:
            times=[m.fir_walltime(stage,u) for u in [1,10,20,40,80]]
            self.assertEqual(times,sorted(times))
            self.assertGreaterEqual(times[0],m.FIR_WALLTIMES[stage][0])
            for u in [1,10,40]:self.assertGreater(m.fir_walltime(stage,u,2),m.fir_walltime(stage,u))
        for stage,u,attempt in [('bad',1,1),('ESVEE',0,1),('ESVEE',1,3),('ESVEE',1000,1)]:
            with self.assertRaises(ValueError):m.fir_walltime(stage,u,attempt)

    def test_completed_six_case_runtime_maxima_fit_initial_floors(self):
        # Dec8–10 successful task elapsed maxima (minutes), excluding queue/failed attempts.
        maxima={'REDUX':35.1,'SAGE_SOMATIC':45.9,'SAGE_GERMLINE':1.6,
                'ESVEE':17.4,'VIRUSBREAKEND':34.9,'AMBER':3.6,'COBALT':12.6,
                'BAMTOOLS':6.8,'CIDER':9.2,'LILAC':2.1,'PURPLE':1.9,
                'SAGE_APPEND.*':10.4,'LINX_VISUALISER':1.4}
        for stage,minutes in maxima.items():
            self.assertGreater(m.fir_walltime(stage,1)*60,minutes*2)
        # Retain allowance for the much longer historical viral tasks too.
        self.assertGreater(m.fir_walltime('VIRUSBREAKEND',1),13+21/60)

    def test_rendering_keeps_redux_sample_binding_and_generic_default(self):
        rows=self.rows(); base=m.plan(rows); redux=m.redux_plan(rows)
        old=m.render_config(base,redux)
        self.assertNotIn('Fir supports',old)
        m.apply_fir_walltimes(base,redux)
        new=m.render_config(base,redux,walltime_policy=m.FIR_WALLTIME_POLICY)
        self.assertIn('][meta.sample_id]',new)
        self.assertIn('Math.ceil(value *',new)
        self.assertIn('task.attempt in [1,2]',new)
        self.assertIn(m.render_rna_config(),new)
        self.assertIn((ROOT/'workflow/conf/lane_alignment_resources.config').read_text(),new)

    def test_site_defaults_are_isolated(self):
        env=dict(os.environ,WIGITS_WORKFLOW_DIR=str(ROOT/'workflow'),WIGITS_RUN_ROOT='/tmp/test-run')
        for site,expected in [('fir',m.FIR_WALLTIME_POLICY),('narval','unset')]:
            result=subprocess.check_output(['bash','-c',
                'source "$WIGITS_WORKFLOW_DIR/conf/'+site+'_paths.env"; printf "%s" "${WIGITS_WALLTIME_POLICY:-unset}"'],env=env,text=True)
            self.assertEqual(result,expected)
