#!/usr/bin/env bash
#SBATCH --job-name=fir-recovery-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:20:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4
set -u
repo="$(readlink -f "${1:?published repository required}")"
out="$(readlink -m "${2:?new evidence directory required}")"
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?pin the published test source}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
mkdir -p "$out/inputs" "$out/markers"
python3 - "$out" <<'PY'
from pathlib import Path
import sys
out=Path(sys.argv[1])
for name,size in [('dna.R1',30400000000),('dna.R2',30400000000),('rna.R1',43750000000),('rna.R2',43750000000)]:
    with (out/'inputs'/name).open('xb') as f:f.truncate(size)  # Sparse metadata proxies; never read.
(out/'inputs/native.vcf').write_text('synthetic sentinel, not a clinical VCF\n')
(out/'base.config').write_text('''process {
 executor='local'
 cpus=64
 memory=176.GB
 time=5.h
 beforeScript=':'
 errorStrategy='finish'
 maxRetries=0
 withName: '.*:READ_ALIGNMENT_RNA:STAR_ALIGN' { memory=144.GB; time=8.h }
}
executor.cpus=512
executor.memory=2048.GB
process.maxForks=1
''')
PY
export WIGITS_FIR_RECOVERY_SITE=fir WIGITS_RECOVERY_WORKFLOW="$repo/workflow"
export WIGITS_FIR_RECOVERY_STAR_MIN_HOURS=12 WIGITS_FIR_RECOVERY_EXCLUDE_NODES=fc30622,fc30628
export WIGITS_SLURM_ACCOUNT=synthetic WIGITS_APPTAINER_MODULE=apptainer/1.3.5
export NXF_OFFLINE=true NXF_ANSI_LOG=false NXF_OPTS='-Xms512m -Xmx3g'
# A synthetic local executor inside this Slurm allocation never submits Fir tasks.
cd "$out"
nextflow run "$repo/tests/fir_alignment_recovery_canary.nf" -c "$out/base.config" \
    --inputs "$out/inputs" --markers "$out/markers" -work-dir "$out/work" \
    -dump-hashes json -with-trace "$out/baseline.trace" > "$out/baseline.log" 2>&1
python3 - "$out" <<'PY'
import csv,json,hashlib
from pathlib import Path
import sys
out=Path(sys.argv[1]);rows=list(csv.DictReader((out/'baseline.trace').open(),delimiter='\t'))
assert len(rows)==3 and all(r['status']=='COMPLETED' for r in rows),rows
snap={}
for row in rows:
    paths=list((out/'work').glob(row['hash']+'*'));assert len(paths)==1
    for name in ['.command.sh','done.txt']:
        p=paths[0]/name;snap[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
(out/'before.json').write_text(json.dumps(snap,indent=2)+'\n')
PY
nextflow run "$repo/tests/fir_alignment_recovery_canary.nf" -c "$out/base.config" \
    --inputs "$out/inputs" --markers "$out/markers" -work-dir "$out/work" \
    -resume -dump-hashes json -with-trace "$out/control.trace" > "$out/control.log" 2>&1
python3 - "$out" <<'PY'
import csv,sys
from pathlib import Path
rows=list(csv.DictReader((Path(sys.argv[1])/'control.trace').open(),delimiter='\t'))
assert len(rows)==3 and all(r['status']=='CACHED' for r in rows),rows
PY
nextflow -trace nextflow.processor.TaskProcessor run "$repo/tests/fir_alignment_recovery_canary.nf" -c "$out/base.config" \
    -c "$repo/workflow/conf/fir_alignment_recovery.config" \
    --inputs "$out/inputs" --markers "$out/markers" --add_retry true \
    -work-dir "$out/work" -resume -dump-hashes json -with-trace "$out/recovery.trace" > "$out/recovery.log" 2>&1
python3 - "$out" "$WIGITS_TEST_SOURCE_SHA" <<'PY'
import csv,json,hashlib
from collections import Counter
from pathlib import Path
import sys
out=Path(sys.argv[1]);rows=list(csv.DictReader((out/'recovery.trace').open(),delimiter='\t'));counts=Counter(r['status'] for r in rows)
assert counts==dict(CACHED=3,FAILED=2,COMPLETED=2),counts
for p,digest in json.loads((out/'before.json').read_text()).items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==digest,p
allocations={}
for row in rows:
    if '(RETRY)' not in row['name']:continue
    paths=list((out/'work').glob(row['hash']+'*'));assert len(paths)==1,paths
    cpus,ram,millis=map(int,(paths[0]/'.wigits-resources.tsv').read_text().split())
    stage='STAR' if 'STAR_ALIGN' in row['name'] else 'BWA'
    expected=(12 if row['status']=='FAILED' else 18) if stage=='STAR' else (5 if row['status']=='FAILED' else 8)
    assert cpus==64 and ram==(144 if stage=='STAR' else 176)*1024**3,(stage,cpus,ram)
    assert millis==expected*3600000,(stage,millis,expected)
    allocations[stage+'_'+row['status']]=dict(cpus=cpus,memory_bytes=ram,hours=expected)
(out/'completion.json').write_text(json.dumps(dict(status='PASS',source_commit=sys.argv[2],nextflow='26.04.4',counts=counts,allocations=allocations,successful_cache_and_somatic_sentinel_unchanged=True,scope='synthetic local processes inside Slurm; no patient analysis or Fir submission'),indent=2)+'\n')
for path in (out/'inputs').iterdir():path.unlink()  # This canary's sparse files only.
print((out/'completion.json').read_text())
PY
