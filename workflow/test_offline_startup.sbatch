#!/usr/bin/env bash
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH --job-name=offline-startup
set -eo pipefail
here="${WIGITS_WORKFLOW_DIR:?Set the published workflow directory}"
config="$(readlink -f "${1:?native site JSON}")";out="$(readlink -m "${2:?separate startup-test directory}")"
py="${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}"
# Module names are the existing site binding, never new environment installs.
readarray -t modules < <("$py" - "$config" <<'PY'
import json,sys
c=json.load(open(sys.argv[1]));print(c['nextflow_module']);print(c['apptainer_module'])
PY
)
export NXF_OFFLINE=true
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load "${modules[0]}" "${modules[1]}"
set -u
export PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME SBATCH_DEPENDENCY
mkdir -p "$out"
"$py" "$here/check_offline_startup.py" --config "$config" --out "$out"
