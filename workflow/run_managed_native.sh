#!/usr/bin/env bash
# Selected only by a newly frozen Fir data-management policy.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
package="${1:?package}";id="${2:?analysis ID}";shift 2
run="$(dirname "$package")";here="$package/workflow"
source "$package/site.env"
policy="$package/data_management.json"
export WIGITS_MANAGED_RUN=1 WIGITS_MANAGED_QC=1
py="${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}"
# No scientific process is replaced. Stage one is native process selection;
# stage two is native documented existing-output intake (REDUX directories).
mkdir -p "$run/state/data_management"
if [[ ! -f "$run/state/data_management/analysis_completed.json" ]]; then
if [[ ! -f "$run/state/data_management/checkpoint.json" ]]; then
  python3 "$here/build_input_resources.py" --samplesheet "$package/samplesheet.csv" \
    --out "$run/state/input_resources.config" --evidence "$run/state/input_resources.json"
  WIGITS_EXECUTION_ROOT="$run/stages" bash "$here/run_oncoanalyser_frontenac.sh" \
    alignment "$package/samplesheet.csv" -c "$run/state/input_resources.config" \
    -c "$here/conf/rna_duplicate_marking.config" "$@" --processes_manual alignment,redux,bamtools --publish_dir_mode copy
  # Move only independently published products on this same scratch filesystem.
  "$py" "$here/managed_native.py" adopt-alignment --run-dir "$run" --config "$policy"
fi
if [[ ! -f "$run/state/data_management/early_cleanup.json" ]]; then
  "$py" "$here/case_laboratory_qc.py" case-input --run-dir "$run" --config "$policy"
  WIGITS_EXECUTION_ROOT="$run/stages" bash "$here/run_laboratory_qc.sbatch" \
    "$run/state/data_management/case_qc_manifest.json" "$run/stages/lab_qc"
  "$py" "$here/case_laboratory_qc.py" retain-case --run-dir "$run" --config "$policy"
  bash "$here/run_case_rna_qc.sh" "$run" "$policy"
  "$py" "$here/fir_data_management.py" early-cleanup --run-dir "$run" --config "$policy" --apply
fi
export WIGITS_RESTART_RNA_QC="$run/state/data_management/rna_qc.json"
# The isolated source only restores the saved RNA QC inputs to native MultiQC.
source_json="$($py "$here/managed_native.py" source --run-dir "$run" --config "$policy")"
export WIGITS_MANAGED_SOURCE="$(printf '%s' "$source_json" | "$py" -c 'import json,sys;print(json.load(sys.stdin)["source"])')"
WIGITS_EXECUTION_ROOT="$(dirname "$run")" bash "$here/run_oncoanalyser_frontenac.sh" \
  "$id" "$run/state/data_management/restart.csv" -c "$run/state/input_resources.config" "$@" --publish_dir_mode copy
"$py" "$here/managed_native.py" native-complete --run-dir "$run" --config "$policy"
if [[ -f "$package/optional_extensions.json" ]]; then
  set +u
  source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
  module load "$NEXTFLOW_MODULE" "$APPTAINER_MODULE"
  set -u
  bash "$here/run_optional_extensions.sh" "$package/optional_extensions.json" "$run/extensions"
fi
"$py" "$here/managed_native.py" complete --run-dir "$run" --config "$policy"
fi
# The launcher started a nohup watcher on the login node. Compute writes only
# a local readiness request and waits for scratch release, never a Globus call.
# RC2 return continues independently after the nearline copy releases this slot.
"$py" "$here/fir_data_management.py" request-stage --run-dir "$run" --config "$policy"
"$py" "$here/fir_data_management.py" wait-stage --run-dir "$run" --config "$policy"
