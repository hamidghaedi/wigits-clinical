#!/usr/bin/env bash
#SBATCH --job-name=narval-site-canary
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:10:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
repo="$(readlink -f "${1:?published source required}")"
out="$(readlink -m "${2:?new test output directory required}")"
image="$(readlink -f "${3:?existing ESVEE image required}")"
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?pin the test source}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
mkdir -p "$out"
# This Frontenac canary has /global roots, unlike the actual Narval worker.
printf "process.executor='local'\napptainer.runOptions='-B /home,/global,/cvmfs'\n" > "$out/local.config"
export WIGITS_WORKFLOW_DIR="$repo/workflow" WIGITS_SLURM_ACCOUNT=synthetic
export WIGITS_APPTAINER_MODULE=apptainer/1.3.5 WIGITS_CONTAINER_DIR="$(dirname "$image")"
export NXF_OFFLINE=true NXF_ANSI_LOG=false
unset WIGITS_RECOVERY_WORKFLOW
cd "$out"
nextflow run "$repo/tests/test_esvee_recovery_config.nf" \
    -c "$repo/workflow/conf/narval.config" -c "$out/local.config" \
    -with-apptainer "$image" --outdir "$out/results" -work-dir "$out/work" \
    -with-trace "$out/trace.tsv" > "$out/nextflow.stdout.txt" 2> "$out/nextflow.stderr.txt"
python3 - "$out" "$WIGITS_TEST_SOURCE_SHA" <<'PY'
import csv,json,sys
from pathlib import Path
p=Path(sys.argv[1]);r=list(csv.DictReader((p/'trace.tsv').open(),delimiter='\t'))
assert len(r)==1 and r[0]['status']=='COMPLETED' and r[0]['exit']=='0',r
versions=(p/'results/versions.txt').read_text()
assert 'Esvee version 2.0.1' in versions and '17.0.21' in versions,versions
(p/'completion.json').write_text(json.dumps(dict(status='PASS',source_commit=sys.argv[2],site_config='narval.config',jdk='17.0.21',esvee='2.0.1',scope='existing container version test only; no patient data or Narval jobs'),indent=2)+'\n')
print((p/'completion.json').read_text())
PY
