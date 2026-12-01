"""Runtime routing and legacy QC reuse; no real transfer or genomic scans."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import test_fir_data_management as fixtures
import fir_data_management as dm
import case_laboratory_qc as dna
import rna_laboratory_qc as rna


class ScratchOutputTests(unittest.TestCase):
    def setUp(self):
        fixtures.StorageTests.setUp(self)
        self.cfg.update(output_root=self.cfg['scratch_root'],deliverables_root=str(self.root/'scratch/deliverables'))

    # Reuse only the fixture, not inherited assertions about the legacy layout.
    def test_compact_retention_and_nearline_gate_do_not_write_project(self):
        before={str(p):p.read_bytes() for p in (self.root/'project').rglob('*') if p.is_file()}
        dm.save(dm.state(self.run)/'analysis_completed.json',dict(status='COMPLETED'))
        original=dm.project_directory
        def scratch_only(path,root):
            self.assertTrue(Path(path).resolve().is_relative_to(self.root/'scratch'))
            return original(path,root)
        with patch.object(dm,'project_directory',side_effect=scratch_only):
            with self.assertRaisesRegex(ValueError,'Transfer failed'):
                dm.transfer(self.run,self.cfg,True,fixtures.FakeGlobus(fail='1'),stage_only=True)
            self.assertEqual(len(list((self.run/'results').rglob('*.bam'))),3)
            client=fixtures.FakeGlobus()
            # Reuse the same persisted transfer task ID after the simulated failure.
            client.requests['1']=[(r['source'],r['nearline']) for r in dm.read(dm.state(self.run)/'return_plan.json')]
            result=dm.transfer(self.run,self.cfg,True,client,stage_only=True)
        self.assertEqual(result['status'],'STAGED')
        self.assertEqual(len(list((self.root/'nearline').rglob('*.bam'))),3)
        self.assertFalse(list((self.run/'results').rglob('*.bam')))
        retained=dm.retained_directory(self.run,self.cfg)
        self.assertTrue((retained/'package/case_manifest.json').is_file())
        self.assertFalse(list(retained.rglob('*.bam')))
        self.assertEqual(before,{str(p):p.read_bytes() for p in (self.root/'project').rglob('*') if p.is_file()})

    def test_legacy_qc_migrates_paths_and_reuses_report_without_project_writes(self):
        m=dm.manifest(self.run);m['phase']='Phase_1';dm.save(self.run/'package/case_manifest.json',m)
        site=self.root/'project/site.json';dm.save(site,dict(lab_qc=dict(stager='existing-stager.py')))
        self.cfg['site_config']=str(site)
        for kind in ('analyses','rna_analyses'):
            folder=self.root/'project/qc'/kind/'A1';report=folder/'report';report.mkdir(parents=True)
            (report/'case.multiqc_report.html').write_text('completed report')
            dm.save(folder/'metrics.json',dict(status='COMPLETE',analysis_id='A1',phase='Phase_1',samples=[dict(acquisition_run_id='RUN_R',metrics_directory=str(report/'qc'))]))
        old=self.root/'project/qc/rna_analyses/A1/metrics.json'
        dm.save(dm.state(self.run)/'rna_qc_retained.json',dict(status='COMPLETE',metrics=str(old),rseqc_modules=['existing']))
        before={str(p):p.read_bytes() for p in (self.root/'project').rglob('*') if p.is_file()}
        with patch.object(dna.subprocess,'run') as execute:
            dna.redeliver_case(self.run,self.cfg);rna.redeliver(self.run,self.cfg)
        self.assertEqual(execute.call_count,2)
        self.assertTrue(all(c.args[0][-2:]==['--local-root',self.cfg['scratch_root']] for c in execute.call_args_list))
        for kind in ('analyses','rna_analyses'):
            path=self.root/'scratch/qc'/kind/'A1/metrics.json'
            self.assertTrue(dm.read(path)['samples'][0]['metrics_directory'].startswith(str(path.parent)))
            self.assertEqual(len(dm.qc_record_paths(self.cfg,kind)),1)
        self.assertEqual(dm.read(dm.state(self.run)/'rna_qc_retained.json')['metrics'],str(self.root/'scratch/qc/rna_analyses/A1/metrics.json'))
        self.assertEqual(before,{str(p):p.read_bytes() for p in (self.root/'project').rglob('*') if p.is_file()})
        self.assertTrue(str(rna.resources(self.cfg)['containers']['multiqc_image']).startswith(str(self.root/'project')))

    def test_output_boundary_rejects_unrelated_storage_and_old_destination(self):
        with self.assertRaises(ValueError):dm.output_root(dict(self.cfg,output_root=str(self.root/'outside')))
        with self.assertRaises(ValueError):dm.retained_directory(self.run,dict(self.cfg,deliverables_root=str(self.root/'project/deliverables')))


if __name__=='__main__':unittest.main()
