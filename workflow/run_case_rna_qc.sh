#!/usr/bin/env bash
# Internal reusable stage: no alignment, calling or raw/BAM copies.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
here="${WIGITS_WORKFLOW_DIR:?Bind published workflow}"
run="${1:?case run}";policy="${2:?worker policy}";shift 2
py="${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}"
if "$py" "$here/rna_laboratory_qc.py" is-current --run-dir "$run" --config "$policy"; then
  "$py" "$here/rna_laboratory_qc.py" redeliver --run-dir "$run" --config "$policy"
  exit 0
fi
description="$($py "$here/rna_laboratory_qc.py" case-input --run-dir "$run" --config "$policy" "$@")"
status="$(printf '%s' "$description" | "$py" -c 'import json,sys;print(json.load(sys.stdin)["status"])')"
[[ "$status" != NOT_APPLICABLE ]] || exit 0
export WIGITS_SITE_ENV="$run/package/site.env"
bash "$here/run_rna_laboratory_qc.sbatch" "$run/state/data_management/rna_qc_manifest.json" "$run/stages/rna_qc"
"$py" "$here/rna_laboratory_qc.py" retain --run-dir "$run" --config "$policy"
