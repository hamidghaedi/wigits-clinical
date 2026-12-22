import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1]/'workflow/report_resources.py'
spec=importlib.util.spec_from_file_location('report_resources',SCRIPT)
report=importlib.util.module_from_spec(spec);spec.loader.exec_module(report)


def parent(job='101',state='COMPLETED',cpu='00:32:00',elapsed='60'):
    return dict(Cluster='synthetic',JobIDRaw=job,JobName='example',State=state,
                ExitCode='0:0',AllocCPUS='64',AllocTRES='cpu=64,mem=24G,node=1',
                ElapsedRaw=elapsed,TotalCPU=cpu,MaxRSS='',Eligible='2026-01-01T00:00:00',
                Start='2026-01-01T00:00:20')


class ResourceReportTests(unittest.TestCase):
    def test_completion_hook_preserves_native_exit_even_if_reporting_fails(self):
        launcher=SCRIPT.with_name('run_oncoanalyser_frontenac.sh').read_text()
        tail='status=0\n'+launcher.split('status=0\n',1)[1]
        for native_exit in [0,7]:
            for report_exit in [0,1]:
                with self.subTest(native_exit=native_exit,report_exit=report_exit), tempfile.TemporaryDirectory() as tmp:
                    root=Path(tmp);(root/'logs').mkdir()
                    marker=root/'called.json'
                    (root/'report_resources.py').write_text('import json,pathlib,sys\n'
                        f'pathlib.Path({str(marker)!r}).write_text(json.dumps(sys.argv[1:]))\n'
                        f'raise SystemExit({report_exit})\n')
                    prefix=f'set -e\nHERE={str(root)!r}\nRUN_DIR={str(root)!r}\nSLURM_JOB_ID=101\nCMD=(bash -c "exit {native_exit}")\n'
                    result=subprocess.run(['bash','-c',prefix+tail],cwd=root,capture_output=True,text=True)
                    self.assertEqual(result.returncode,native_exit,result.stderr)
                    self.assertEqual(json.loads(marker.read_text()),['--run-dir',str(root),'--job-id','101'])

    def test_qc_execution_trace_discovers_cached_and_failed_jobs(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'execution_trace.txt').write_text('native_id\tname\tstatus\tpeak_rss\n101\tLAB_WGS_METRICS(normal)\tCACHED\t40 GB\n102\tLAB_WGS_METRICS(tumour)\tFAILED\t-\n')
            jobs=report.discover(root)
            self.assertEqual(set(jobs),{'101','102'})
            self.assertEqual(jobs['101']['nextflow_peak_rss'],'40 GB')

    def test_qc_launcher_uses_current_policy_after_frozen_environment(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);runtime=root/'new/workflow';runtime.mkdir(parents=True)
            script=SCRIPT.with_name('run_laboratory_qc.sbatch').read_text()
            script=script.replace('source /cvmfs/soft.computecanada.ca/config/profile/bash.sh',': # fixture module initialization')
            script=script.replace('module load "$NEXTFLOW_MODULE" "$APPTAINER_MODULE"',': # fixture module load')
            launcher=runtime/'run_laboratory_qc.sbatch';launcher.write_text(script)
            (runtime/'report_resources.py').write_text('pass\n')
            site=root/'site.env';site.write_text('export WIGITS_WORKFLOW_DIR=/old/release/workflow\nexport WIGITS_SITE_CONFIG=/old/release/workflow/conf/fir.config\nNEXTFLOW_MODULE=test\nAPPTAINER_MODULE=test\nCONTAINER_DIR=/images\nSLURM_ACCOUNT_CPU=test\n')
            manifest=root/'input.json';manifest.write_text('{}')
            capture=root/'capture.txt'
            command=f'module() {{ :; }}; export -f module; nextflow() {{ printf "%s\\n" "$@" > "{capture}"; printf "%s\\n" "$WIGITS_QC_MEMORY_WORKFLOW" >> "{capture}"; }}; export -f nextflow; git() {{ echo current-qc-sha; }}; export -f git; export WIGITS_WORKFLOW_DIR="{runtime}" WIGITS_SITE_ENV="{site}"; bash "{launcher}" "{manifest}" "{root}/out"'
            result=subprocess.run(['bash','-c',command],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            args=capture.read_text()
            self.assertIn(str(runtime/'laboratory_qc.nf'),args)
            self.assertIn(str(runtime/'conf/fir_qc_memory.config'),args)
            self.assertIn('current-qc-sha',args)
            self.assertEqual(args.splitlines()[-1],str(runtime))

    def test_qc_reporting_failure_preserves_qc_exit(self):
        script=SCRIPT.with_name('run_laboratory_qc.sbatch').read_text()
        tail='status=0\n'+script.split('status=0\n',1)[1]
        for qc_exit in [0,1]:
            for report_exit in [0,1]:
                with tempfile.TemporaryDirectory() as td:
                    root=Path(td)
                    (root/'report_resources.py').write_text(f'raise SystemExit({report_exit})\n')
                    prefix=f'set -e\nHERE={str(root)!r}\nTASK_ROOT={str(root)!r}\nMANIFEST=synthetic\nCONTAINER_DIR=synthetic\nSLURM_ACCOUNT_CPU=test\nRELEASE_COMMIT=test\npolicy_args=()\nunset WIGITS_LAB_QC_CONFIG\nnextflow() {{ return {qc_exit}; }}\n'
                    result=subprocess.run(['bash','-c',prefix+tail],capture_output=True,text=True)
                    self.assertEqual(result.returncode,qc_exit,result.stderr)

    def test_slurm_times_and_memory(self):
        self.assertEqual(report.seconds('1-12:46:17'),132377)
        self.assertEqual(report.seconds('00:00.250'),.25)
        self.assertEqual(report.gib('1048576K'),1)
        self.assertIsNone(report.gib(''))

    def test_queue_separates_dependency_hold_from_eligible_wait(self):
        p=parent()
        p.update(Submit='2026-01-01T00:00:00',Eligible='2026-01-01T01:00:00',
                 Start='2026-01-01T01:05:00')
        row=report.usage_rows({'101':{}},[p],[])[0]
        self.assertEqual(row['queue_seconds'],300)
        self.assertEqual(row['pre_eligible_seconds'],3600)
        self.assertEqual(row['submitted_to_start_seconds'],3900)

    def test_unknown_and_reversed_queue_times_do_not_become_zero(self):
        p=parent();p.update(Submit='Unknown',Eligible='Unknown')
        row=report.usage_rows({'101':{}},[p],[])[0]
        self.assertEqual(row['queue_seconds'],'')
        self.assertEqual(row['pre_eligible_seconds'],'')
        self.assertEqual(row['submitted_to_start_seconds'],'')
        p=parent();p['Start']='2025-12-31T23:00:00'
        self.assertEqual(report.usage_rows({'101':{}},[p],[])[0]['queue_seconds'],'')

    def test_actual_zero_queue_wait_is_kept(self):
        p=parent();p.update(Submit=p['Eligible'],Start=p['Eligible'])
        row=report.usage_rows({'101':{}},[p],[])[0]
        self.assertEqual(row['queue_seconds'],0)
        self.assertEqual(row['pre_eligible_seconds'],0)
        self.assertEqual(report.duration(0),'0:00:00')
        self.assertEqual(report.duration(''),'Unavailable')

    def test_html_shows_queue_durations_and_overlap_limit(self):
        p=parent();p['Submit']='2026-01-01T00:00:00'
        rows=report.usage_rows({'101':{}},[p],[])
        rendered=report.render(Path('/synthetic'),rows,[],'2026-01-01')
        self.assertIn('Eligible queue wait',rendered)
        self.assertIn('Median eligible queue wait',rendered)
        self.assertIn('0:00:20',rendered)
        self.assertIn('Parallel job waits overlap',rendered)

    def test_case_timing_uses_interval_union_not_sum_of_parallel_waits(self):
        a=parent(job='101',elapsed='60')
        a.update(Submit='2026-01-01T00:00:00',Eligible='2026-01-01T00:00:00',
                 Start='2026-01-01T00:01:00',End='2026-01-01T00:02:00')
        b={**a,'JobIDRaw':'102'}
        c={**a,'JobIDRaw':'103','State':'CANCELLED','ElapsedRaw':'0',
           'Start':'Unknown','End':'2026-01-01T00:01:30'}
        head={**a,'JobIDRaw':'104','Start':a['Submit']}
        rows=[{'job_id':j,'kind':'workflow_task'} for j in ['101','102','103']]
        rows.append({'job_id':'104','kind':'support'})
        result=report.case_timing(rows,[a,b,c,head])
        self.assertEqual(result['window_seconds'],120)
        self.assertEqual(result['any_analysis_running_seconds'],60)
        self.assertEqual(result['no_analysis_running_while_eligible_pending_seconds'],60)
        self.assertEqual(result['scientific_attempts'],3)

    def test_case_timing_missing_end_is_unavailable(self):
        p=parent()
        rows=[{'job_id':'101','kind':'workflow_task'}]
        self.assertIsNone(report.case_timing(rows,[p]))
        self.assertIsNone(report.case_timing(rows,[]))

    def test_parent_not_added_to_steps_and_memory_uses_batch(self):
        p=parent()
        batch={**p,'JobIDRaw':'101.batch','MaxRSS':'12G'}
        rows=report.usage_rows({'101':{}},[p,batch],[])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['cpu_seconds'],1920)
        self.assertEqual(rows[0]['cpu_use_percent'],50)
        self.assertEqual(rows[0]['average_busy_cpus'],32)
        self.assertEqual(rows[0]['rss_fraction_percent'],50)
        self.assertEqual(rows[0]['queue_seconds'],20)

    def test_live_zero_cpu_is_not_zero_efficiency(self):
        p=parent(state='RUNNING',cpu='00:00:00')
        row=report.usage_rows({'101':{}},[p],[])[0]
        self.assertEqual(row['cpu_use_percent'],'')
        live=[dict(JobID='101.batch',NTasks='1',AveCPU='00:16:00',MaxRSS='6G')]
        row=report.usage_rows({'101':{}},[p],live)[0]
        self.assertEqual(row['cpu_use_percent'],25)
        self.assertEqual(row['cpu_measurement'],'live_batch_estimate')

    def test_unsuccessful_costs_and_gpu_counts(self):
        p=parent(state='CANCELLED by 1',cpu='00:00:00')
        p['AllocTRES']='cpu=64,mem=24G,node=1,gres/gpu=2,gres/gpu:a100=2'
        row=report.usage_rows({'101':{}},[p],[])[0]
        self.assertEqual(row['cpu_use_percent'],'')
        self.assertAlmostEqual(row['allocated_core_hours'],64/60,places=4)
        self.assertEqual(row['allocated_gpus'],2)
        self.assertAlmostEqual(row['gpu_card_hours'],2/60,places=4)

    def test_repeated_submission_logs_and_trace_count_each_job_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'logs').mkdir();(root/'results/pipeline_info').mkdir(parents=True)
            line='[SLURM] submitted process NFCORE_TEST:ALIGN (example) > jobId: 101; workDir: /none\n'
            (root/'.nextflow.log').write_text(line+line)
            (root/'logs/nextflow_head_old.log').write_text(line)
            (root/'results/pipeline_info/execution_trace.txt').write_text('native_id\tname\t%cpu\tpeak_rss\n101\tNFCORE_TEST:ALIGN (example)\t3200%\t4 GB\n')
            jobs=report.discover(root)
            self.assertEqual(list(jobs),['101'])
            self.assertEqual(jobs['101']['nextflow_cpu_percent'],'3200%')

    def test_html_escapes_labels_and_uses_weighted_cpu_use(self):
        rows=report.usage_rows({'101':{'task':'<script>'},'102':{}},
                               [parent(),parent(job='102',cpu='00:00:00',elapsed='120')],[])
        rendered=report.render(Path('/synthetic'),rows,[],'2026-01-01')
        self.assertIn('&lt;script&gt;',rendered)
        self.assertNotIn('<script>',rendered)
        self.assertIn('16.67',rendered)  # 1920/(64*(60+120))*100, not mean percentages.

    def test_offline_cli_writes_reports_without_scheduler(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=root/'input.psv'
            p=parent()
            raw.write_text('|'.join(p)+'\n'+'|'.join(p.values())+'\n')
            result=subprocess.run(['python3',str(SCRIPT),'--run-dir',str(root),'--job-id','101',
                                   '--sacct-file',str(raw)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            out=root/'results/pipeline_info/resource_usage'
            self.assertTrue((out/'resource_usage.csv').exists())
            self.assertTrue((out/'resource_usage.html').exists())
            self.assertIn('50.0',(out/'resource_usage.csv').read_text())


if __name__=='__main__':unittest.main()
