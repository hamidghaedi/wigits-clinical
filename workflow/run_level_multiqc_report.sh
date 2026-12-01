#!/usr/bin/env bash
# Human entry: run_level_multiqc_report.sh <original_run_id> [--select SAMPLE=ANALYSIS]
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
config="${WIGITS_DATA_MANAGEMENT_CONFIG:-$here/../config/data_management.json}"
if [[ "${1:-}" == --config ]]; then config="${2:?config JSON}"; shift 2; fi
run="${1:?Usage: run_level_multiqc_report.sh [--config policy.json] RUN_ID [--select SAMPLE=ANALYSIS]}";shift
py="${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}"
# All discovery/rendering runs under Slurm. No BAM/FASTQ scans in this command.
workflow="$($py -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["workflow_directory"])' "$config")"
export WIGITS_WORKFLOW_DIR="$workflow"
account="$($py -c 'import json,sys;print(json.load(open(sys.argv[1]))["account"])' "$config")"
sbatch --account="$account" --job-name="run-qc-$run" --export=ALL \
  "$workflow/run_data_management.sbatch" --aggregate "$config" "$run" "$@"
