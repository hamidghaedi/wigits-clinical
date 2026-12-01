#!/usr/bin/env bash
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --time=2-00:00:00
# Reuse a historical completed native analysis; never invoke native callers.
set -euo pipefail
here="${WIGITS_WORKFLOW_DIR:?Bind the new released workflow directory}"
run="$(readlink -f "${1:?existing analysis directory}")";policy="$(readlink -f "${2:?Fir policy JSON}")";mode="${3:-}"
[[ -z "$mode" || "$mode" == --qc-only ]] || { echo 'Only --qc-only is supported' >&2;exit 2; }
py="${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}"
export WIGITS_MANAGED_QC=1
if [[ "$mode" != --qc-only ]]; then
  "$py" "$here/fir_data_management.py" preflight --config "$policy"
fi
"$py" "$here/managed_native.py" existing-input --run-dir "$run" --config "$policy"
if [[ ! -f "$run/state/data_management/early_cleanup.json" ]]; then
  "$py" "$here/case_laboratory_qc.py" case-input --run-dir "$run" --config "$policy" --allow-missing-fastq
  export WIGITS_SITE_ENV="$run/package/site.env"
  # The frozen old site.env may point WIGITS_WORKFLOW_DIR at its old source;
  # run_laboratory_qc captures HERE first, preserving this new QC implementation.
  bash "$here/run_laboratory_qc.sbatch" "$run/state/data_management/case_qc_manifest.json" "$run/stages/lab_qc"
  "$py" "$here/case_laboratory_qc.py" retain-case --run-dir "$run" --config "$policy"
  bash "$here/run_case_rna_qc.sh" "$run" "$policy" --allow-missing-fastq
  "$py" "$here/fir_data_management.py" early-cleanup --run-dir "$run" --config "$policy" --apply
fi
[[ "$mode" != --qc-only ]] || exit 0
"$py" "$here/managed_native.py" existing-complete --run-dir "$run" --config "$policy"
account="$($py -c 'import json,sys;print(json.load(open(sys.argv[1]))["account"])' "$policy")"
sbatch --wait --account="$account" --export="ALL,WIGITS_WORKFLOW_DIR=$here" \
  --output="$run/logs/storage-%j.out" --error="$run/logs/storage-%j.err" \
  "$here/run_data_management.sbatch" --stage "$run" "$policy"
