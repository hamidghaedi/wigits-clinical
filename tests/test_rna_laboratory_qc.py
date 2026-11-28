import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import rna_laboratory_qc as rna
import fir_data_management as dm


class RnaQcTests(unittest.TestCase):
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

    def test_resource_overrides_keep_qc_annotation_explicit(self):
        cfg=dict(project_root='/project/mohcc',rna_qc=dict(annotation_bed='/qc/explicit.bed'))
        self.assertEqual(rna.resources(cfg)['annotation_bed'],'/qc/explicit.bed')
        self.assertIn('v44',rna.resources(cfg)['annotation_label'])
        self.assertTrue(rna.resources(cfg)['containers']['rseqc_image'].endswith('rseqc-5.0.3.sif'))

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
