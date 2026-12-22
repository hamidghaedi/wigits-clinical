import json
from pathlib import Path
import sys
import tempfile
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import rna_laboratory_qc as rna
import fir_data_management as dm


class RnaQcTests(unittest.TestCase):
    def test_completed_rna_delivery_retries_without_metric_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);run=root/'run';project=root/'project';report=project/'qc/rna_analyses/A1/report'
            dm.save(run/'package/case_manifest.json',dict(case_id='KQ0001',analysis_id='A1'))
            report.mkdir(parents=True);(report/'KQ0001.multiqc_report.html').write_text('existing report')
            metrics=report.parent/'metrics.json'
            dm.save(metrics,dict(status='COMPLETE',phase='Phase_1',samples=[dict(acquisition_run_id='RUN_R')]))
            dm.save(dm.state(run)/'rna_qc_retained.json',dict(status='COMPLETE',metrics=str(metrics)))
            site=root/'site.json';dm.save(site,dict(lab_qc=dict(stager='stager.pyz')))
            cfg=dict(project_root=str(project),site_config=str(site))
            before=(report/'KQ0001.multiqc_report.html').stat()
            with patch.object(rna.subprocess,'run') as execute:
                rna.redeliver(run,cfg);rna.redeliver(run,cfg)
            self.assertEqual(execute.call_count,2)
            self.assertEqual(dm.read(report/'rna_delivery.json')['reports'][0]['run_id'],'RUN_R')
            self.assertTrue(report.stat().st_mode & 0o2000)
            self.assertEqual((report/'KQ0001.multiqc_report.html').stat().st_mtime_ns,before.st_mtime_ns)

    def test_current_shell_entry_replays_delivery_only(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);fake=root/'fake-python'
            fake.write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "$CALL_LOG"\nexit 0\n');fake.chmod(0o700)
            env=dict(os.environ,WIGITS_QC_PYTHON=str(fake),WIGITS_WORKFLOW_DIR=str(Path(rna.__file__).parent),CALL_LOG=str(root/'calls'))
            subprocess.run(['bash',str(Path(rna.__file__).with_name('run_case_rna_qc.sh')),'absent-run','policy.json'],env=env,check=True)
            calls=(root/'calls').read_text().splitlines()
            self.assertEqual(len(calls),2);self.assertIn('is-current',calls[0]);self.assertIn('redeliver',calls[1])

    def test_raw_read_pairs_and_base_weighted_q30(self):
        with tempfile.TemporaryDirectory() as tmp:
            files=[]
            for i,(reads,bases,q30) in enumerate([(2,100,90),(6,900,450)]):
                path=Path(tmp)/f'{i}.json'
                dm.save(path,dict(summary=dict(before_filtering=dict(total_reads=reads,total_bases=bases,q30_bases=q30))))
                files.append(path)
            result=rna.raw_counts(files)
            self.assertEqual(result['raw_reads'],8);self.assertEqual(result['raw_read_pairs'],4)
            self.assertEqual(result['raw_q30_pct'],54)
            self.assertIsNone(rna.raw_counts([])['raw_read_pairs'])

    def test_native_star_log_pairs_are_not_doubled(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'Log.final.out'
            path.write_text('Number of input reads | 100\nUniquely mapped reads % | 90%\n% of reads mapped to multiple loci | 5%\n')
            self.assertEqual(rna.star_counts(path),dict(star_input_pairs=100,star_unique_pct=90,star_multimapped_pct=5))
            self.assertIsNone(rna.star_counts(Path(tmp)/'missing')['star_input_pairs'])

    def test_historical_raw_reference_rejects_lane_count_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);index=root/'index.json';log=root/'Log.final.out'
            log.write_text('Number of input reads | 400\n')
            dm.save(index,{'RUN':{'RNA':dict(raw_read_pairs=100,files={})}})
            cfg=dict(rna_qc=dict(raw_reference_index=str(index)))
            self.assertIsNone(rna.raw_reference(cfg,'RUN','RNA',str(log)))
            dm.save(index,{'RUN':{'RNA':dict(raw_read_pairs=400,files={'raw.json':'/original.json'})}})
            self.assertEqual(rna.raw_reference(cfg,'RUN','RNA',str(log))['files'],{'raw.json':'/original.json'})
            self.assertIsNone(rna.raw_reference(cfg,'DIFFERENT_RUN','RNA',str(log)))

    def test_rseqc_is_additional_and_can_be_disabled_explicitly(self):
        cfg=dict(project_root='/project/mohcc')
        self.assertEqual(set(rna.resources(cfg)['containers']),{'fastp_image','multiqc_image','rseqc_image'})
        self.assertEqual(len(rna.resources(cfg)['rseqc_modules']),7)
        cfg['rna_qc']={'rseqc_enabled':False}
        self.assertEqual(rna.resources(cfg)['rseqc_modules'],[])
        self.assertEqual(set(rna.resources(cfg)['containers']),{'fastp_image','multiqc_image'})
        self.assertIn('MOHCCN',rna.resources(cfg)['criteria_id'])

    def test_isofox_enrichment_is_not_mislabelled_as_ribosomal_or_coding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'summary.tsv'
            path.write_text('TotalFragments\tEnrichedGenePercent\tSplicedFragmentPerc\tFragLength50th\n100\t0.5\t0.8\t175\n')
            result=rna.isofox_summary(path)
            self.assertEqual(result['native_fragment_median'],175)
            self.assertIsNone(result['rrna_fraction_pct']);self.assertIsNone(result['coding_fraction_pct'])

    def test_report_uses_only_minimum_and_native_panels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);metrics=root/'metrics';metrics.mkdir()
            sid='KQ0001-RNA'
            dm.save(metrics/(sid+'_L001.fastp.json'),dict(summary=dict(before_filtering=dict(total_reads=160000000,total_bases=24000000000,q30_bases=19200000000))))
            (metrics/'old.read_distribution.txt').write_text('not part of minimum')
            (metrics/'old_fastqc').mkdir()
            (root/'logo').write_text('test');(root/'css').write_text('test')
            manifest=root/'input.json'
            dm.save(manifest,dict(criteria_id='MOHCCN',scope='case',samples=[dict(run_id='CASE',sample_id=sid)],expected_samples={'CASE':[sid]}))
            previous=Path.cwd()
            try:
                os.chdir(root)
                rna.prepare(SimpleNamespace(manifest=str(manifest),run='CASE',metrics=str(metrics),logo=str(root/'logo'),css=str(root/'css'),commit='test'))
                result=dm.read(root/'provenance/summary.json')[sid]
                self.assertEqual(result['raw_read_pairs'],80000000)
                self.assertEqual(result['raw_q30_pct'],80)
                config=dm.read(root/'multiqc_config.json')
                self.assertEqual(config['module_order'],[{'fastp':{'generalstats':False}},{'star':{'generalstats':False}},{'picard':{'generalstats':False}},'custom_content'])
                self.assertFalse((root/'qc/old.read_distribution.txt').exists())
                self.assertFalse((root/'qc/old_fastqc').exists())
            finally:os.chdir(previous)

    def test_cleanup_requires_retained_rna_metrics_when_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp)/'run';dm.save(run/'package/case_manifest.json',dict(runnable_libraries=dict(rna={})))
            with self.assertRaisesRegex(ValueError,'RNA laboratory metrics'):dm.require_rna_qc(run,dict(require_rna_qc=True))
            dm.save(dm.state(run)/'rna_qc_retained.json',dict(status='COMPLETE'))
            dm.require_rna_qc(run,dict(require_rna_qc=True))

    def test_run_discovery_uses_rna_manifest_and_retained_qc_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lab=root/'original.csv'
            lab.write_text('case_submitter_id,sample_submitter_id,analyte_type,tumor_descriptor,specimen_type,tissue_preservation_method,lanes,fastq_parent_dir\nKQ0001,KQ0001-RNA,RNA,Primary,Tissue,Frozen,1,/nas/RUN_R/fastq\nKQ0002,KQ0002-RNA,RNA,Primary,Tissue,Frozen,1,/nas/RUN_R/fastq\n')
            site=root/'site.json';dm.save(site,dict(laboratory_sources=[dict(glob=str(lab),phase='Phase_1')],lab_qc=dict(logo='/logo',css='/css')))
            qc=root/'qc/rna_analyses/A1';(qc/'metrics').mkdir(parents=True)
            (qc/'metrics/log.txt').write_text('retained')
            dm.save(qc/'metrics.json',dict(status='COMPLETE',analysis_id='A1',samples=[dict(sample_id='KQ0001-RNA',acquisition_run_id='RUN_R',metrics_directory=str(qc/'metrics'),fastqs=[],raw_qc_unavailable='Raw was not retained',bam='/absent.bam')]))
            cfg=dict(project_root=str(root),site_config=str(site));result=rna.aggregate('RUN_R',cfg)
            manifest=dm.read(result['manifest'])
            self.assertEqual(manifest['missing_samples'],['KQ0002-RNA'])
            self.assertEqual(manifest['expected_samples'],{'RUN_R':['KQ0001-RNA']})
            self.assertEqual(manifest['samples'][0]['reuse_files'],{'log.txt':str(qc/'metrics/log.txt')})
            self.assertEqual(result['assay'],'rna')
            dm.save(root/'qc/rna_analyses/A2/metrics.json',dict(status='COMPLETE',analysis_id='A2',samples=dm.read(qc/'metrics.json')['samples']))
            with self.assertRaisesRegex(ValueError,'Multiple RNA QC attempts'):rna.aggregate('RUN_R',cfg)
            self.assertEqual(len(dm.read(rna.aggregate('RUN_R',cfg,['KQ0001-RNA=A2'])['manifest'])['samples']),1)


if __name__=='__main__':unittest.main()
