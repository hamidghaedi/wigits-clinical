#!/usr/bin/env bash
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --time=1-00:00:00
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
here="${WIGITS_WORKFLOW_DIR:?Bind the released workflow directory}"
py="${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}"
printf '%s storage entry=%s job=%s\n' "$(date -u +%FT%TZ)" "${1:-}" "${SLURM_JOB_ID:-none}"
trap 'result=$?; printf "%s storage exit=%s\n" "$(date -u +%FT%TZ)" "$result" >&2' EXIT
if [[ "${1:-}" == --return-only ]]; then
  shift;run="${1:?existing run directory}";config="${2:?policy JSON}";shift 2
  "$py" "$here/fir_data_management.py" start --mode return-only --run-dir "$run" --config "$config" "$@"
elif [[ "${1:-}" == --watch ]]; then
  shift;run="${1:?existing run directory}";config="${2:?policy JSON}";shift 2
  "$py" "$here/fir_data_management.py" start --mode watch --run-dir "$run" --config "$config" "$@"
elif [[ "${1:-}" == --preflight ]]; then
  "$py" "$here/fir_data_management.py" preflight --config "${2:?policy JSON}"
elif [[ "${1:-}" == --existing || "${1:-}" == --existing-case ]]; then
  mode="$1";shift;run="${1:?existing run directory or patient ID}";config="${2:?policy JSON}";shift 2
  if [[ "$mode" == --existing-case ]]; then
    run="$($py "$here/fir_data_management.py" resolve-case --case "$run" --config "$config" | "$py" -c 'import json,sys;print(json.load(sys.stdin)["run_directory"])')"
  fi
  # The heavy existing-case QC entry may run on Slurm. Its independent login
  # watcher owns all Globus commands; no compute-node preflight/API calls.
  if [[ -z "${SLURM_JOB_ID:-}" ]]; then
    "$py" "$here/fir_data_management.py" preflight --config "$config"
  fi
  "$py" "$here/managed_native.py" existing-input --run-dir "$run" --config "$config"
  if [[ ! -f "$run/state/data_management/analysis_completed.json" ]]; then
    "$py" "$here/managed_native.py" existing-complete --run-dir "$run" --config "$config" "$@"
  fi
  # Historical source FASTQs may be gone; disclose missing raw QC, never infer it.
  # Keep BAM-derived run-assessment metrics before retiring their warm BAMs.
  if [[ ! -f "$run/state/data_management/case_qc_retained.json" ]]; then
    "$py" "$here/case_laboratory_qc.py" case-input --run-dir "$run" --config "$config" --allow-missing-fastq
    export WIGITS_SITE_ENV="$run/package/site.env" WIGITS_MANAGED_QC=1
    bash "$here/run_laboratory_qc.sbatch" "$run/state/data_management/case_qc_manifest.json" "$run/stages/lab_qc" -resume
    "$py" "$here/case_laboratory_qc.py" retain-case --run-dir "$run" --config "$config"
    printf '{"status":"COMPLETE"}\n' > "$run/state/data_management/case_qc_retained.json"
  else
    "$py" "$here/case_laboratory_qc.py" redeliver-case --run-dir "$run" --config "$config"
  fi
  export WIGITS_SITE_ENV="$run/package/site.env"
  bash "$here/run_case_rna_qc.sh" "$run" "$config" --allow-missing-fastq
  # All selected readers and required QC are now complete. Retire the exact
  # consumed replicas before admitting the next case, including legacy resumes.
  "$py" "$here/fir_data_management.py" early-cleanup --run-dir "$run" --config "$config" --apply
  exec bash "$here/run_data_management.sbatch" --stage "$run" "$config"
elif [[ "${1:-}" == --aggregate ]]; then
  shift; config="${1:?policy JSON}";run="${2:?run ID}";shift 2
  result="$($py "$here/case_laboratory_qc.py" aggregate --config "$config" --run-id "$run" "$@")"
  input="$(printf '%s' "$result" | "$py" -c 'import json,sys;print(json.load(sys.stdin)["manifest"])')"
  out="$(printf '%s' "$result" | "$py" -c 'import json,sys;print(json.load(sys.stdin)["run_directory"])')"
  # This is a standalone Fir command, not a child of a native controller.
  # Bind the worker explicitly instead of falling back to Frontenac's site.env.
  readarray -t roots < <("$py" - "$config" <<'ROOTS'
import json,sys
c=json.load(open(sys.argv[1]));print(c['project_root']);print(c['scratch_root'])
worker=c.get('worker') or (json.load(open(c['site_config'])).get('site','fir') if c.get('site_config') else 'fir')
if worker not in ('fir','narval','frontenac'):raise ValueError('Unsupported QC worker: '+worker)
print(worker)
ROOTS
  )
  export WIGITS_PROJECT_ROOT="${roots[0]}" WIGITS_SCRATCH_ROOT="${roots[1]}"
  export WIGITS_RUN_ROOT="$out" WIGITS_SITE_ENV="$here/conf/${roots[2]}_paths.env"
  export WIGITS_MANAGED_QC=1
  assay="$(printf '%s' "$result" | "$py" -c 'import json,sys;print(json.load(sys.stdin).get("assay","dna"))')"
  if [[ "$assay" == rna ]]; then
    bash "$here/run_rna_laboratory_qc.sbatch" "$input" "$out"
    "$py" "$here/rna_laboratory_qc.py" deliver --config "$config" --run "$run"
  else
    bash "$here/run_laboratory_qc.sbatch" "$input" "$out"
    "$py" "$here/case_laboratory_qc.py" deliver-aggregate --config "$config" --run-id "$run"
  fi
elif [[ "${1:-}" == --stage ]]; then
  shift;run="${1:?run directory}";config="${2:?policy JSON}"
  if [[ -f "$run/state/data_management/returned.json" ]]; then exit 0; fi
  if [[ -n "${SLURM_JOB_ID:-}" ]]; then
    "$py" "$here/fir_data_management.py" request-stage --run-dir "$run" --config "$config"
    "$py" "$here/fir_data_management.py" wait-stage --run-dir "$run" --config "$config"
  else
    "$py" "$here/fir_data_management.py" start --mode archive --run-dir "$run" --config "$config"
  fi
else
  run="${1:?run directory}";config="${2:?policy JSON}"
  "$py" "$here/fir_data_management.py" start --mode return-only --run-dir "$run" --config "$config"
fi
