#!/usr/bin/env bash
#SBATCH --job-name=narval-rna-time-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:30:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
repo=$(readlink -f "${1:?published source}")
out=$(readlink -m "${2:?new output directory}")
native=$(readlink -f "${3:?pinned native source}")
image=$(readlink -f "${4:?native samtools image}")
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?pin source SHA}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
[[ ! -e "$out" ]]
mkdir -p "$out"
export NXF_OFFLINE=true NXF_ANSI_LOG=false WIGITS_TEST_EXECUTOR=local
export WIGITS_RUNTIME_WORKFLOW="$repo/workflow"
bash "$repo/tests/run_narval_local_spill_canary.sbatch" "$repo" "$out/native" "$native" "$image" > "$out/native.log" 2>&1
cd "$out/native"
printf "process { withName: '.*:READ_ALIGNMENT_RNA:SAMTOOLS_SORT' { cache=true } }\n" > cache.config
nextflow run main.nf -c test.config -c "$repo/workflow/conf/narval_rna_sort_storage.config" -c cache.config \
    --samtools_image "$image" -work-dir "$out/native/work" -resume -with-trace cache-warm.tsv > cache-warm.log 2>&1
nextflow run main.nf -c test.config -c "$repo/workflow/conf/narval_rna_sort_storage.config" -c cache.config \
    -c "$repo/workflow/conf/narval_rna_sort_walltime.config" --samtools_image "$image" \
    -work-dir "$out/native/work" -resume -with-trace time-resume.tsv > time-resume.log 2>&1
python3 - "$out/native" <<'PY'
import csv,sys
from pathlib import Path
p=Path(sys.argv[1]);rows=list(csv.DictReader((p/'time-resume.tsv').open(),delimiter='\t'))
assert len(rows)==3 and all(r['status']=='CACHED' for r in rows),rows
PY
bash "$repo/tests/run_rna_resource_canary.sbatch" "$repo" "$out/resources" \
    "$repo/workflow/conf/narval_rna_sort_walltime.config" narval > "$out/resources.log" 2>&1
mkdir "$out/retry"
cd "$out/retry"
python3 - <<'PY'
from pathlib import Path
with Path('input.bam').open('wb') as f:f.truncate(867686337427)
Path('local.config').write_text("process.executor='local'\nexecutor.cpus=128\nexecutor.memory=1024.GB\n")
PY
nextflow run "$repo/tests/test_narval_rna_sort_retry.nf" \
    -c "$repo/workflow/conf/rna_sort_resources.config" \
    -c "$repo/workflow/conf/narval_rna_sort_walltime.config" -c local.config \
    --mode retry --input "$out/retry/input.bam" -work-dir "$out/retry/work" -with-trace retry.tsv > retry.log 2>&1
mkdir "$out/resume"
cd "$out/resume"
cp "$out/retry/local.config" local.config
set +e
nextflow run "$repo/tests/test_narval_rna_sort_retry.nf" \
    -c "$repo/workflow/conf/rna_sort_resources.config" -c local.config \
    --mode resume --input "$out/retry/input.bam" -work-dir "$out/resume/work" \
    -with-trace old-failed.tsv > old-failed.log 2>&1
old_exit=$?
set -e
[[ "$old_exit" -ne 0 ]] || { echo 'Baseline must fail under old 10h fixture' >&2; exit 2; }
nextflow run "$repo/tests/test_narval_rna_sort_retry.nf" \
    -c "$repo/workflow/conf/rna_sort_resources.config" \
    -c "$repo/workflow/conf/narval_rna_sort_walltime.config" -c local.config \
    --mode resume --input "$out/retry/input.bam" -work-dir "$out/resume/work" \
    -resume -with-trace recovered.tsv > recovered.log 2>&1
python3 - "$out" "$WIGITS_TEST_SOURCE_SHA" <<'PY'
import csv,json,sys
from pathlib import Path
out=Path(sys.argv[1]);rows=list(csv.DictReader((out/'retry/retry.tsv').open(),delimiter='\t'))
assert len(rows)==2,rows
alloc=[]
for row in rows:
    a,b=row['hash'].split('/');work=next((out/'retry/work'/a).glob(b+'*'))
    alloc.append([int(x) for x in (work/'allocation.tsv').read_text().split()])
assert alloc==[[1,24,64,112],[2,36,64,112]],alloc
assert [r['status'] for r in rows]==['FAILED','COMPLETED'],rows
old=list(csv.DictReader((out/'resume/old-failed.tsv').open(),delimiter='\t'))
recovered=list(csv.DictReader((out/'resume/recovered.tsv').open(),delimiter='\t'))
assert len(old)==2 and all(r['status']=='FAILED' for r in old),old
assert len(recovered)==1 and recovered[0]['status']=='COMPLETED',recovered
a,b=recovered[0]['hash'].split('/');work=next((out/'resume/work'/a).glob(b+'*'))
recovered_alloc=[int(x) for x in (work/'allocation.tsv').read_text().split()]
assert recovered_alloc==[1,24,64,112],recovered_alloc
resources=json.loads((out/'resources/completion.json').read_text())
assert resources['status']=='PASS'
# Remove only sparse synthetic metadata, never any production input.
(out/'retry/input.bam').unlink()
result=dict(status='PASS',source_commit=sys.argv[2],scope='published-source Slurm allocation; nested executor local',
    actual_native_samtools=True,all_100000_records_preserved=True,
    time_only_change_preserves_native_sort_and_unrelated_cache=True,
    generic_CPU_RAM_and_other_RNA_stage_rules_unchanged=True,
    retry_allocations=alloc,resume_after_two_old_failures=recovered_alloc,production_genomic_inputs_used=False,
    real_24h_or_36h_runtime_benchmarked=False,resource_results=resources)
(out/'observed.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
PY
