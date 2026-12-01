#!/usr/bin/env bash
#SBATCH --account=def-hpcg6049_cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --time=1:00:00
set -eo pipefail
repo="$(readlink -f "${1:?published source checkout}")";out="$(readlink -m "${2:?canary root}")"
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
export WIGITS_WORKFLOW_DIR="$repo/workflow" WIGITS_MANAGED_QC=1
export PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME SBATCH_DEPENDENCY
mkdir -p "$out"
# Existing copied small metric products only; both raw input and BAM paths are absent.
for scope in case run; do
  bash "$repo/workflow/run_laboratory_qc.sbatch" "$out/${scope}_manifest.json" "$out/${scope}_execution"
done
python3 - "$out" <<'PY'
import csv,json,sys
from pathlib import Path
root=Path(sys.argv[1]);reports=[]
for scope,label in [('case','CASE_QC_CANARY'),('run','RUN_QC_CANARY')]:
    run=root/(scope+'_execution');trace=list(csv.DictReader((run/'execution_trace.txt').open(),delimiter='\t'))
    assert all('LAB_FASTQ_QC' not in r['name'] and 'LAB_WGS_METRICS' not in r['name'] and 'LAB_INSERT_METRICS' not in r['name'] for r in trace),trace
    result=json.loads((run/'results'/label/'_SUCCESS').read_text());assert len(result['samples'])==2
    reports.append(dict(scope=scope,report=str(run/'results'/label/(label+'.multiqc_report.html')),tasks=len(trace)))
(root/'reporting_test.json').write_text(json.dumps(dict(status='PASS',reports=reports,raw_or_bam_reads=0),indent=2)+'\n')
PY
