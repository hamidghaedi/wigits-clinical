import csv
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import fir_data_management as dm
import case_laboratory_qc as qc
import managed_native as managed


class FakeGlobus:
    def __init__(self,fail=None):self.requests={};self.deleted=[];self.fail=fail;self.counter=0;self.done=set()
    def mkdir(self,endpoint,path):Path(path).mkdir(parents=True,exist_ok=True)
    def task(self,task):return dict(status='SUCCEEDED' if task in self.done else 'FAILED')
    def access_preflight(self,*args,**kwargs):return dict(status='READY')
    def transfer(self,receipt,source,destination,items):
        if Path(receipt).exists():return dm.read(receipt)['task_id']
        self.counter+=1;task=str(self.counter);self.requests[task]=items;dm.save(receipt,dict(task_id=task));return task
    def wait(self,task,receipt):
        if task==self.fail:raise ValueError('Transfer failed')
        for source,dest in ([] if task in self.done else self.requests.get(task,[])):
            p=Path(dest);p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,p)
        self.done.add(task)
        result=dict(status='SUCCEEDED',task_id=task);dm.save(receipt,result);return result
    def call(self,command,remote):
        p=Path(remote.split(':',1)[1])
        if command=='stat':return dict(type='file') if p.is_file() else dict(code='NotFound')
        if command=='rm':p.unlink();self.deleted.append(str(p));return {}
        raise AssertionError(command)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.cfg=dict(worker='fir',project_root=str(self.root/'project'),scratch_root=str(self.root/'scratch'),
            nearline_root=str(self.root/'nearline'),rc2_alignment_root=str(self.root/'NAS/analysis/alignments'),
            fir_collection='FIR',rc2_collection='RC2',replace_rc2_alignments=True)
        self.run=self.root/'scratch/analysis/WiGiTS/test/A1';(self.run/'package').mkdir(parents=True)
        self.libs={kind:dict(sample_submitter_id='KQ0001-'+suffix,analyte_type='RNA' if kind=='rna' else 'DNA')
                   for kind,suffix in [('tumor','DNA'),('normal','gDNA'),('rna','RNA')]}
        self.files=[]
        for kind,lib in self.libs.items():
            sid=lib['sample_submitter_id'];run='RUN_N' if kind=='normal' else 'RUN_R' if kind=='rna' else 'RUN_T'
            folder=self.run/'results/KQ0001/alignments'/sid;folder.mkdir(parents=True)
            bam=folder/(sid+('.bam' if kind=='rna' else '.redux.bam'));bam.write_bytes(b'original-bam');Path(str(bam)+'.bai').write_bytes(b'index')
            if kind!='rna':
                for suffix in ('redux.bqr.tsv','redux.jitter_params.tsv','redux.ms_table.tsv.gz','redux.duplicate_freq.tsv'):(folder/(sid+'.'+suffix)).write_bytes(b'context')
                d=self.run/'results/KQ0001/bamtools'/sid;d.mkdir(parents=True);(d/(sid+'.bam_metric.flag_counts.tsv')).write_text('flags')
            for mate in (1,2):
                p=self.root/'scratch/fastq'/run/sid/f'{sid}_S1_L001_R{mate}_001.fastq.gz';p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'raw')
                self.files.append(dict(sample_id=sid,run_id=run,lane=1,mate=str(mate),chunk='001',destination=str(p)))
        self.m=dict(case_id='KQ0001',analysis_id='A1',run_directory=str(self.run),runnable_libraries=self.libs,files=self.files,source_files={})
        dm.save(self.run/'package/case_manifest.json',self.m)
        self.work=self.run/'stages/alignment/work/aa/bb';self.work.mkdir(parents=True);(self.work/'temporary.bam').write_bytes(b'work')
        (self.work/'.command.sh').write_text('native command')
        dm.checkpoint(self.run,self.cfg)
        dm.save(dm.state(self.run)/'alignment_completed.json',dict(status='COMPLETED'))
        dm.save(self.root/'project/qc/analyses/A1/metrics.json',dict(status='COMPLETE',analysis_id='A1'))

    def test_checkpoint_preserves_redux_context_and_rna_identity(self):
        with (dm.state(self.run)/'restart.csv').open() as f:rows=list(csv.DictReader(f))
        self.assertEqual([r['filetype'] for r in rows],['redux_dir','bamtools_dir','redux_dir','bamtools_dir','bam','bai'])
        self.assertEqual({r['sample_id'] for r in rows},{'KQ0001-DNA','KQ0001-gDNA','KQ0001-RNA'})
        self.assertTrue(all(Path(r['filepath']).exists() for r in rows))
        p=self.run/'results/KQ0001/alignments/KQ0001-DNA/KQ0001-DNA.redux.bqr.tsv';p.unlink()
        with self.assertRaisesRegex(ValueError,'sidecar'):dm.checkpoint(self.run,self.cfg)

    def test_project_copy_keeps_inheritance_on_existing_and_new_directories(self):
        source=self.root/'copy_source';(source/'nested').mkdir(parents=True)
        (source/'nested/file.txt').write_text('retained');source.chmod(0o750);(source/'nested').chmod(0o750)
        dest=self.root/'project/retained';dest.mkdir();dest.chmod(0o750)
        dm.copy_project_tree(source,dest,self.cfg['project_root'])
        for directory in (dest,dest/'nested'):
            self.assertTrue(directory.stat().st_mode & stat.S_ISGID)
            self.assertEqual(directory.stat().st_gid,Path(self.cfg['project_root']).stat().st_gid)
        self.assertEqual((dest/'nested/file.txt').read_text(),'retained')
        # The same operation on retry must not remove setgid again.
        dm.copy_project_tree(source,dest,self.cfg['project_root'])
        self.assertTrue(dest.stat().st_mode & stat.S_ISGID)
        self.assertFalse(source.stat().st_mode & stat.S_ISGID)

    def test_project_copy_preserves_bulk_exclusions(self):
        self.cfg['deliverables_root']=str(self.root/'project/deliverables')
        dest=Path(dm.retain_compact(self.run,self.cfg))
        self.assertFalse(list(dest.rglob('*.bam')))
        self.assertTrue((dest/'package/case_manifest.json').is_file())
        self.assertTrue((dest/'package').stat().st_mode & stat.S_ISGID)

    def test_project_directory_rejects_paths_outside_configured_project(self):
        with self.assertRaises(ValueError):dm.project_directory(self.root/'outside',self.cfg['project_root'])

    def test_unchanged_retained_file_is_not_rewritten(self):
        source=self.root/'source.txt';source.write_text('retained')
        target=self.root/'project/copy.txt';dm.copy_project_file(source,target)
        before=target.stat()
        with patch.object(dm.shutil,'copy2',side_effect=AssertionError('Unnecessary rewrite')):
            dm.copy_project_file(source,target)
        self.assertEqual(target.stat().st_ino,before.st_ino)
        self.assertEqual(target.stat().st_mtime_ns,before.st_mtime_ns)

    def test_partial_copy_failure_preserves_existing_deliverable_and_names_paths(self):
        source=self.root/'source.txt';source.write_text('complete new data')
        target=self.root/'project/copy.txt';target.write_text('old data')
        def fail(src,dst):
            Path(dst).write_text('partial')
            raise OSError(122,'Disk quota exceeded')
        with patch.object(dm.shutil,'copy2',side_effect=fail):
            with self.assertRaises(OSError) as raised:dm.copy_project_file(source,target)
        self.assertIn(str(source),str(raised.exception));self.assertIn(str(target),str(raised.exception))
        self.assertEqual(target.read_text(),'old data')
        self.assertEqual(source.read_text(),'complete new data')
        self.assertFalse(list(target.parent.glob('.retained-copy-*')))

    def test_replacement_uses_new_inode_instead_of_truncating_existing_file(self):
        source=self.root/'source.txt';source.write_text('complete new data')
        target=self.root/'project/copy.txt';target.write_text('old data');inode=target.stat().st_ino
        original=dm.shutil.copy2
        def reject_existing(src,dst):
            if Path(dst)==target:raise OSError(122,'Existing-object write refused')
            return original(src,dst)
        with patch.object(dm.shutil,'copy2',side_effect=reject_existing):dm.copy_project_file(source,target)
        self.assertEqual(target.read_text(),source.read_text());self.assertNotEqual(target.stat().st_ino,inode)

    def test_project_json_write_failure_preserves_previous_receipt(self):
        target=self.root/'project/receipt.json';dm.save(target,dict(status='RETAINED'))
        def fail(data,stream,**kwargs):
            stream.write('{')
            raise OSError(122,'Disk quota exceeded')
        with patch.object(dm.json,'dump',side_effect=fail):
            with self.assertRaises(OSError):dm.project_save(target,dict(status='NEW'),self.cfg['project_root'])
        self.assertEqual(dm.read(target),dict(status='RETAINED'))
        self.assertFalse(list(target.parent.glob('.retained-json-*')))

    def test_existing_destination_link_does_not_modify_external_file(self):
        source=self.root/'source.txt';source.write_text('retained')
        outside=self.root/'outside.txt';outside.write_text('external')
        target=self.root/'project/copy.txt';target.symlink_to(outside)
        dm.copy_project_file(source,target)
        self.assertFalse(target.is_symlink());self.assertEqual(target.read_text(),'retained')
        self.assertEqual(outside.read_text(),'external')

    def test_early_cleanup_deletes_only_closed_stage_and_raw_replicas(self):
        before=[p.read_bytes() for p in (self.run/'results').rglob('*.bam')]
        out=dm.early_cleanup(self.run,self.cfg,False);self.assertFalse(out['apply']);self.assertTrue(Path(self.files[0]['destination']).exists())
        dm.early_cleanup(self.run,self.cfg,True)
        self.assertTrue(all(not Path(r['destination']).exists() for r in self.files))
        self.assertFalse((self.work/'temporary.bam').exists());self.assertTrue((self.work/'.command.sh').exists())
        self.assertEqual(before,[p.read_bytes() for p in (self.run/'results').rglob('*.bam')])
        self.assertTrue((dm.state(self.run)/'restart.csv').exists())

    def test_no_cleanup_before_retained_case_qc(self):
        (self.root/'project/qc/analyses/A1/metrics.json').unlink()
        with self.assertRaises(FileNotFoundError):dm.early_cleanup(self.run,self.cfg,True)
        self.assertTrue(Path(self.files[0]['destination']).exists())

    def test_shared_pending_input_is_not_deleted(self):
        other=dict(self.m,analysis_id='A2',run_directory=str(self.root/'other'))
        dm.save(self.root/'project/file_manifests/A2/case_manifest.json',other)
        h=self.root/'other/state/head_job.txt';h.parent.mkdir(parents=True);h.write_text('77')
        with patch.object(dm.subprocess,'check_output',return_value='77\n'):
            with self.assertRaisesRegex(ValueError,'another active'):dm.early_cleanup(self.run,self.cfg,True)
        self.assertTrue(Path(self.files[0]['destination']).exists())

    def test_work_symlinks_do_not_delete_published_or_external_files(self):
        outside=self.root/'keep.bam';outside.write_bytes(b'keep');(self.work/'link.bam').symlink_to(outside)
        self.assertNotIn(outside,dm.work_bulk(self.run/'stages/alignment/work',[]))
        dm.early_cleanup(self.run,self.cfg,True);self.assertTrue(outside.exists())

    def test_return_mapping_uses_each_library_acquisition_and_original_nas_names(self):
        rows=dm.transfer(self.run,self.cfg)
        self.assertEqual(len(rows),6)
        self.assertIn('/RUN_N/KQ0001-gDNA/KQ0001-gDNA.analysis_ready.bam',rows[2]['destination'])
        self.assertTrue(all('.tar' not in r['nearline'] and '.cram' not in r['nearline'] for r in rows))
        self.assertTrue(all(Path(r['source']).exists() for r in rows))

    def test_no_archive_or_cleanup_until_all_selected_readers_complete(self):
        with self.assertRaisesRegex(ValueError,'readers'):dm.transfer(self.run,self.cfg,True,FakeGlobus())
        self.assertTrue(list((self.run/'results').rglob('*.bam')))

    def test_failed_nearline_transfer_preserves_scratch(self):
        dm.save(dm.state(self.run)/'analysis_completed.json',dict(status='COMPLETED'))
        with self.assertRaisesRegex(ValueError,'Transfer failed'):dm.transfer(self.run,self.cfg,True,FakeGlobus(fail='1'))
        self.assertEqual(len(list((self.run/'results').rglob('*.bam'))),3)

    def test_stage_releases_scratch_return_can_fail_and_recover_independently(self):
        dm.save(dm.state(self.run)/'analysis_completed.json',dict(status='COMPLETED'))
        client=FakeGlobus();stage=dm.transfer(self.run,self.cfg,True,client,stage_only=True)
        self.assertEqual(stage['status'],'STAGED');self.assertFalse(list((self.run/'results').rglob('*.bam')))
        self.assertEqual(len(list((self.root/'nearline').rglob('*.bam'))),3);self.assertFalse(client.deleted)
        client.fail='2'
        with self.assertRaisesRegex(ValueError,'Transfer failed'):dm.transfer(self.run,self.cfg,True,client)
        self.assertFalse(client.deleted)
        client.fail=None
        result=dm.transfer(self.run,self.cfg,True,client)
        self.assertEqual(result['status'],'RETURNED');self.assertEqual(len(client.deleted),6)
        self.assertEqual(len(list((self.root/'NAS').rglob('*.bam'))),3)
        self.assertEqual(dm.transfer(self.run,self.cfg,True,client)['status'],'RETURNED')
        self.assertTrue((self.root/'project/retained/A1/results/KQ0001/alignments/KQ0001-DNA/KQ0001-DNA.redux.bqr.tsv').exists())

    def test_return_only_reuses_staging_without_retention_qc_or_scratch_cleanup(self):
        dm.save(dm.state(self.run)/'analysis_completed.json',dict(status='COMPLETED'))
        client=FakeGlobus();dm.transfer(self.run,self.cfg,True,client,stage_only=True)
        # A completed optional work product must remain untouched in recovery.
        sentinel=self.run/'extensions/work/keep.bam';sentinel.parent.mkdir(parents=True);sentinel.write_bytes(b'keep')
        def transfer(receipt,source,destination,items,retry_failed=False):
            self.assertEqual(Path(receipt).name,'rc2_task.json');self.assertTrue(retry_failed)
            return FakeGlobus.transfer(client,receipt,source,destination,items)
        with patch.object(client,'transfer',side_effect=transfer),patch.object(dm,'retain_compact',side_effect=AssertionError('no retention')),patch.object(dm,'work_bulk',side_effect=AssertionError('no work scan')):
            result=dm.transfer(self.run,self.cfg,True,client,return_only=True,retry_failed=True)
        self.assertEqual(result['status'],'RETURNED');self.assertEqual(sentinel.read_bytes(),b'keep')
        self.assertEqual(len(client.deleted),6);self.assertEqual(len(list((self.root/'NAS').rglob('*.bam'))),3)
        self.assertTrue((dm.state(self.run)/'returned.json').is_file())

    def test_failed_return_only_preserves_all_six_nearline_files(self):
        dm.save(dm.state(self.run)/'analysis_completed.json',dict(status='COMPLETED'))
        client=FakeGlobus();dm.transfer(self.run,self.cfg,True,client,stage_only=True)
        before={str(p):p.read_bytes() for p in (self.root/'nearline').rglob('*') if p.is_file()}
        self.assertEqual(len(before),6);client.fail='2'
        with patch.object(dm,'retain_compact',side_effect=AssertionError('no retention')):
            with self.assertRaisesRegex(ValueError,'Transfer failed'):
                dm.transfer(self.run,self.cfg,True,client,return_only=True)
        self.assertEqual(before,{str(p):p.read_bytes() for p in (self.root/'nearline').rglob('*') if p.is_file()})
        self.assertFalse((dm.state(self.run)/'returned.json').exists());self.assertFalse(client.deleted)

    def test_return_only_rejects_missing_or_mismatched_staging_receipt(self):
        dm.save(dm.state(self.run)/'analysis_completed.json',dict(status='COMPLETED'))
        client=FakeGlobus();dm.transfer(self.run,self.cfg,True,client,stage_only=True)
        dm.save(dm.state(self.run)/'nearline_staged.json',dict(status='STAGED',task_id='wrong'))
        with self.assertRaisesRegex(ValueError,'matching successful'):
            dm.transfer(self.run,self.cfg,True,client,return_only=True)
        self.assertFalse(client.deleted)

    def test_existing_native_bootstrap_copies_qc_without_rewriting_results(self):
        dm.save(self.run/'state/native_workflow_completed.json',dict(status='COMPLETED',native_exit=0))
        d=self.run/'work/rna';d.mkdir(parents=True)
        for name in ('Log.final.out','KQ0001-RNA.metrics'):(d/name).write_text('measured')
        before={str(p):p.read_bytes() for p in (self.run/'results').rglob('*') if p.is_file()}
        managed.existing_input(self.run,self.cfg)
        self.assertEqual(before,{str(p):p.read_bytes() for p in (self.run/'results').rglob('*') if p.is_file()})
        self.assertTrue(dm.read(dm.state(self.run)/'rna_qc.json')['KQ0001']['star'])

    def test_failed_optional_head_cannot_be_marked_archive_complete(self):
        p=self.run/'state/head_job.txt';p.write_text('123')
        with patch.object(managed.subprocess,'check_output',return_value='FAILED|1:0|\n'):
            with self.assertRaisesRegex(ValueError,'has not completed'):managed.existing_complete(self.run,self.cfg)
        self.assertFalse((dm.state(self.run)/'analysis_completed.json').exists())

    def test_historical_input_retirement_needs_native_success_but_no_new_qc(self):
        cfg=dict(self.cfg,deliverables_root=str(self.root/'project/deliverables'))
        with patch.object(dm.subprocess,'check_output',return_value=''):
            with self.assertRaises(FileNotFoundError):dm.retire_inputs(self.run,cfg,True)
            dm.save(self.run/'state/native_workflow_completed.json',dict(status='COMPLETED',native_exit=0))
            dm.retire_inputs(self.run,cfg,False)
            self.assertTrue(Path(self.files[0]['destination']).is_file())
            result=dm.retire_inputs(self.run,cfg,True)
        self.assertEqual(result['files'],6)
        dest=self.root/'project/deliverables/WiGiTS_test_A1/RUN_T/KQ0001'
        self.assertTrue((dest/'package/case_manifest.json').is_file())
        self.assertTrue((dest/'state/data_management/input_cleanup.jsonl').is_file())
        self.assertFalse(list(dest.rglob('*.bam')))
        self.assertEqual(len(list((self.run/'results').rglob('*.bam'))),3)

    def test_historical_input_retirement_blocks_live_original_head(self):
        dm.save(self.run/'state/native_workflow_completed.json',dict(status='COMPLETED',native_exit=0))
        (self.run/'state/head_job.txt').write_text('77')
        with patch.object(dm.subprocess,'check_output',return_value='77\n'):
            with self.assertRaisesRegex(ValueError,'still active'):dm.retire_inputs(self.run,self.cfg,True)
        self.assertTrue(Path(self.files[0]['destination']).is_file())

    def test_explicit_successful_recovery_closes_failed_original_head(self):
        dm.save(self.run/'state/native_workflow_completed.json',dict(status='COMPLETED',native_exit=0))
        (self.run/'state/head_job.txt').write_text('123')
        recovery=self.run/'extensions/recovery/release/neo-predict'
        dm.save(recovery/'state/status.json',dict(cases=[dict(case_id='KQ0001',
            blood_ch=dict(status='COMPLETED'),rna_neoantigens=dict(status='COMPLETED'))]))
        (recovery/'state/head_job.txt').write_text('456')
        with patch.object(managed.subprocess,'check_output',side_effect=['FAILED|1:0|\n','COMPLETED|0:0|\n']):
            result=managed.existing_complete(self.run,self.cfg,recovery)
        self.assertEqual(result['status'],'COMPLETED')
        self.assertEqual((self.run/'state/head_job.txt').read_text(),'123')
        dm.save(recovery/'state/status.json',dict(cases=[dict(case_id='KQ0001',
            blood_ch=dict(status='COMPLETED'),rna_neoantigens=dict(status='FAILED'))]))
        with patch.object(managed.subprocess,'check_output',return_value='FAILED|1:0|\n'):
            with self.assertRaisesRegex(ValueError,'not complete'):managed.existing_complete(self.run,self.cfg,recovery)

    def test_case_resolution_refuses_multiple_attempts(self):
        dm.save(self.root/'project/file_manifests/A1/case_manifest.json',self.m)
        self.assertEqual(dm.resolve_case('kq0001',self.cfg),str(self.run))
        other=self.root/'scratch/analysis/second'
        dm.save(other/'package/case_manifest.json',self.m)
        dm.save(self.root/'project/file_manifests/A2/case_manifest.json',dict(self.m,run_directory=str(other)))
        with self.assertRaisesRegex(ValueError,'Expected one analysis'):dm.resolve_case('KQ0001',self.cfg)

    def test_historical_bam_qc_discloses_retired_fastqs_without_faking_raw_metrics(self):
        dm.save(dm.state(self.run)/'rna_qc.json',{})
        site=self.root/'site.json'
        dm.save(site,dict(lab_qc=dict(reference_profiles=[dict(reference='/ref.fa',fai='/ref.fa.fai')],logo='/logo',css='/css')))
        cfg=dict(self.cfg,site_config=str(site))
        for f in self.files:Path(f['destination']).unlink()
        with self.assertRaises(FileNotFoundError):qc.case_input(self.run,cfg)
        data=qc.case_input(self.run,cfg,allow_missing_fastq=True)
        self.assertEqual(len(data['samples']),2)
        self.assertTrue(all(not s['fastqs'] and s['raw_qc_unavailable'] for s in data['samples']))
        self.assertEqual(data['expected_samples'],{'KQ0001':['KQ0001-DNA','KQ0001-gDNA']})

    def test_missing_globus_stops_before_any_transfer_or_deletion(self):
        with patch.object(dm.shutil,'which',return_value=None):
            with self.assertRaisesRegex(ValueError,'Globus CLI is unavailable'):dm.preflight(self.cfg)
        self.assertTrue(Path(self.files[0]['destination']).exists())

    def test_preflight_binds_existing_cli_without_host_python_leakage(self):
        import os
        cfg=dict(self.cfg,globus='/home/ghaedi/globus_env/bin/globus')
        with patch.dict(os.environ,{'PYTHONPATH':'/unrelated/site','PYTHONHOME':'/other'}), \
             patch.object(dm.shutil,'which',return_value=cfg['globus']), \
             patch.object(dm.subprocess,'run',return_value=subprocess.CompletedProcess([],0,stdout='{"type":"dir"}')) as execute:
            result=dm.preflight(cfg)
        self.assertEqual(result['status'],'READY')
        env=execute.call_args.kwargs['env']
        self.assertNotIn('PYTHONPATH',env);self.assertNotIn('PYTHONHOME',env)
        self.assertEqual(env['PYTHONNOUSERSITE'],'1')

    def test_other_worker_policy_is_not_silently_used(self):
        p=self.root/'bad.json';dm.save(p,dict(worker='narval'))
        with self.assertRaisesRegex(ValueError,'Only the Fir'):dm.config(p)

    def test_source_overlay_retains_native_rna_qc_without_analysis_edits(self):
        text=managed.HOOK
        self.assertIn('ch_align_rna_qc_tumor_out',text);self.assertIn('checkIfExists:true',text)
        self.assertNotIn('SAGE(',text);self.assertNotIn('REDUX(',text)


class AggregationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.lab=self.root/'lab.csv';self.lab.write_text('case_submitter_id,sample_submitter_id,analyte_type,tumor_descriptor,specimen_type,tissue_preservation_method,lanes,fastq_parent_dir\nKQ0001,KQ0001-DNA,DNA,Primary,Tissue,Frozen,1,/nas/RUN_T/fastq\nKQ0002,KQ0002-DNA,DNA,Primary,Tissue,Frozen,1,/nas/RUN_T/fastq\n')
        site=dict(laboratory_sources=[dict(glob=str(self.lab),phase='Phase_1')],lab_qc=dict(reference_profiles=[dict(reference='/reference.fa',fai='/reference.fa.fai')],logo='/logo',css='/css'))
        self.site=self.root/'site.json';dm.save(self.site,site)
        self.cfg=dict(project_root=str(self.root),site_config=str(self.site))
        self.add('A1')

    def add(self,aid):
        sid='KQ0001-DNA';d=self.root/'qc/analyses'/aid/'libraries'/sid;d.mkdir(parents=True)
        names=[sid+'.wgs_metrics.txt',sid+'.insert_size_metrics.txt',sid+'.bammetrics.version.txt',sid+'.picard.version.txt']+[sid+'_L001.fastp.'+suffix for suffix in ('json','html','version.txt')]
        for n in names:(d/n).write_text('retained')
        sample=dict(sample_id=sid,run_id='KQ0001',acquisition_run_id='RUN_T',metrics_directory=str(d),fastqs=[dict(label='L001',r1='/deleted.fastq',r2='/deleted.fastq')],bam='/deleted.bam')
        dm.save(self.root/'qc/analyses'/aid/'metrics.json',dict(status='COMPLETE',analysis_id=aid,samples=[sample]))

    def test_posthoc_uses_retained_metrics_without_raw_or_bam(self):
        out=qc.aggregate('RUN_T',self.cfg);m=dm.read(out['manifest'])
        self.assertEqual(m['missing_samples'],['KQ0002-DNA']);self.assertEqual(m['samples'][0]['run_id'],'RUN_T')
        self.assertEqual(set(m['samples'][0]['reuse']),{'fastp','insert','coverage'})
        self.assertEqual(m['original_expected_samples']['RUN_T'],['KQ0001-DNA','KQ0002-DNA'])
        self.assertIn('PARTIAL',m['run_notes']['RUN_T'])

    def test_posthoc_can_reuse_bam_metrics_with_disclosed_missing_raw(self):
        p=self.root/'qc/analyses/A1/metrics.json';data=dm.read(p)
        data['samples'][0].update(fastqs=[],raw_qc_unavailable='Raw QC was not retained')
        dm.save(p,data);out=qc.aggregate('RUN_T',self.cfg);sample=dm.read(out['manifest'])['samples'][0]
        self.assertEqual(set(sample['reuse']),{'insert','coverage'})
        self.assertEqual(sample['raw_qc_unavailable'],'Raw QC was not retained')

    def test_duplicate_attempts_require_explicit_selection(self):
        self.add('A2')
        with self.assertRaisesRegex(ValueError,'Multiple QC attempts'):qc.aggregate('RUN_T',self.cfg)
        out=qc.aggregate('RUN_T',self.cfg,['KQ0001-DNA=A2']);self.assertIn('/A2/',dm.read(out['manifest'])['samples'][0]['metrics_directory'])

    def test_missing_retained_metric_does_not_trigger_recomputation(self):
        next((self.root/'qc/analyses/A1/libraries/KQ0001-DNA').glob('*.wgs_metrics.txt')).unlink()
        with self.assertRaisesRegex(ValueError,'Retained metrics incomplete'):qc.aggregate('RUN_T',self.cfg)

if __name__=='__main__':unittest.main()
