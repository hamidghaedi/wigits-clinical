#!/usr/bin/env bash
#SBATCH --job-name=optional-metadata-test
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:15:00
set -euo pipefail
SOURCE="$(readlink -f "${1:?pinned source checkout required}")"
PLAN="$(readlink -f "${2:?existing metadata plan JSON required}")"
OUT="$(readlink -m "${3:?new test output directory required}")"
[[ ! -e "$OUT" ]] || { echo 'Use a new test output directory' >&2; exit 2; }
set +u
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
mkdir -p "$OUT/probe/lib"
cp "$SOURCE/workflow/lib/OptionalMetadata.groovy" "$OUT/probe/lib/"
cp "$SOURCE/tests/optional_metadata_assertions.nf" "$OUT/probe/main.nf"
cp "$PLAN" "$OUT/plan.json"
git -C "$SOURCE" rev-parse HEAD > "$OUT/source_commit.txt"
cat > "$OUT/local.config" <<'CONFIG'
process {
    executor = 'local'
    withName: '.*' { cpus = 1; memory = 256.MB; time = 2.min }
}
executor.cpus = 4
executor.memory = 4.GB
CONFIG
cd "$OUT/probe"
NXF_SYNTAX_PARSER=v1 nextflow run main.nf --plan "$OUT/plan.json" > "$OUT/assertions.log" 2>&1
# Actual production entry and real metadata, with tiny stub commands only.
# This exercises both task-hashing paths concurrently without accessing BAMs.
for iteration in 1 2 3; do
    mkdir "$OUT/repeat-$iteration"
    cd "$OUT/repeat-$iteration"
    NXF_SYNTAX_PARSER=v1 nextflow run "$SOURCE/workflow/optional_extensions.nf" \
        -entry OPTIONAL_EXTENSIONS -stub-run -c "$OUT/local.config" \
        --plan "$OUT/plan.json" --outdir "$PWD/results" \
        -work-dir "$PWD/work" -with-trace "$PWD/trace.tsv" > run.log 2>&1
done
python3 - "$OUT" <<'CHECK'
from pathlib import Path
import csv,json,sys
root=Path(sys.argv[1]);rows=[]
for trace in sorted(root.glob('repeat-*/trace.tsv')):
    found=list(csv.DictReader(trace.open(),delimiter='\t'))
    assert len(found)==3,found
    assert {r['name'].split(' (')[0].split(':')[-1] for r in found}=={'BLOOD_CH','NEO_PREPARE','NEO_PREDICT'}
    assert all(r['status']=='COMPLETED' and r['exit']=='0' for r in found),found
    rows+=found
assert len(rows)==9
receipt=dict(status='PASS',production_entry='OPTIONAL_EXTENSIONS',metadata_source='copied existing plan JSON; no BAM/VCF reads',repeat_runs=3,successful_stub_tasks=9,scientific_analysis_submitted=False)
(root/'result.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt))
CHECK
