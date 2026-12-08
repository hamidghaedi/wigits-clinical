#!/usr/bin/env bash
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --time=2-00:00:00
#SBATCH --job-name=lab_run_qc
set -eo pipefail
HERE="${WIGITS_WORKFLOW_DIR:?Set WIGITS_WORKFLOW_DIR to the frozen release workflow directory}"
source "${WIGITS_SITE_ENV:-$HERE/conf/frontenac_paths.env}"
if [[ "${WIGITS_MANAGED_QC:-0}" == 1 ]]; then unset WIGITS_LAB_QC_CONFIG; fi
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load "$NEXTFLOW_MODULE" "$APPTAINER_MODULE"
set -u
MANIFEST="$(readlink -f "${1:?manifest.json}")"
TASK_ROOT="$(readlink -m "${2:?execution directory}")"
shift 2
mkdir -p "$TASK_ROOT/logs"
cd "$TASK_ROOT"
RELEASE_COMMIT="${WIGITS_WORKFLOW_COMMIT:-$(git -C "$HERE" rev-parse HEAD)}"
export NXF_APPTAINER_CACHEDIR="$CONTAINER_DIR" NXF_SINGULARITY_CACHEDIR="$CONTAINER_DIR"
export APPTAINER_CACHEDIR="${WIGITS_APPTAINER_CACHE:-$CONTAINER_DIR}" NXF_ANSI_LOG=false
export NXF_SYNTAX_PARSER=v1
policy_args=()
if [[ "${WIGITS_SITE_CONFIG:-}" == */fir.config ]]; then
    export WIGITS_QC_MEMORY_SITE=fir WIGITS_QC_MEMORY_WORKFLOW="$HERE"
    policy_args=(-c "$HERE/conf/fir_qc_memory.config")
    echo 'Coverage QC allocation policy: fir-bammetrics-v2 (CPU/time/filters unchanged)'
fi
status=0
nextflow run "$HERE/laboratory_qc.nf" -entry LAB_RUN_QC \
  -c "${WIGITS_SITE_CONFIG:-$HERE/conf/frontenac.config}" --manifest "$MANIFEST" --outdir "$TASK_ROOT/results" \
  --picard_image "$CONTAINER_DIR/picard-3.1.0.sif" \
  --parabricks_image "$CONTAINER_DIR/clara-parabricks-4.6.0-1.sif" --slurm_account "$SLURM_ACCOUNT_CPU" \
  --fastp_image "$CONTAINER_DIR/fastp-1.0.1--heae3180_0.sif" \
  --multiqc_image "$CONTAINER_DIR/multiqc-1.32--pyhdfd78af_0.sif" \
  --release_tag lab-qc/v0.4.1 --release_commit "$RELEASE_COMMIT" \
  -work-dir "$TASK_ROOT/work" -with-trace "$TASK_ROOT/execution_trace.txt" "$@" "${policy_args[@]}" || status=$?
# Reuse the existing read-only accounting reporter for successful and OOM attempts.
python3 "$HERE/report_resources.py" --run-dir "$TASK_ROOT" \
  --out-dir "$TASK_ROOT/resource_usage" || echo 'QC resource report unavailable; QC exit preserved' >&2
((status == 0)) || exit "$status"

# Delivery follows this QC workflow's success, not a periodic readiness scan.
if [[ -n "${WIGITS_LAB_QC_CONFIG:-}" ]]; then
    python3 - "$WIGITS_LAB_QC_CONFIG" "$MANIFEST" <<'LABQC'
import json, os, subprocess, sys
config=json.load(open(sys.argv[1]));manifest=json.load(open(sys.argv[2]))
for run in sorted({s['run_id'] for s in manifest['samples']}):
    subprocess.run([config['python'],config['dispatcher'],'--config',sys.argv[1],
                    '--deliver-run',run],check=True,
                   env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'})
LABQC
fi
