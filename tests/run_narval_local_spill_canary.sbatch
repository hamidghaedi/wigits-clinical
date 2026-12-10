#!/usr/bin/env bash
#SBATCH --job-name=narval-local-spill-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:25:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
repo=$(readlink -f "${1:?published source}")
out=$(readlink -m "${2:?new output directory}")
native=$(readlink -f "${3:?pinned native source}")
image=$(readlink -f "${4:?native samtools image}")
test_executor=${WIGITS_TEST_EXECUTOR:-slurm}
case "$test_executor" in local|slurm) ;; *) echo 'Test executor must be local or slurm' >&2; exit 2 ;; esac
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?pin source SHA}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
[[ ! -e "$out" ]] || { echo 'Use a new canary output directory' >&2; exit 2; }
mkdir -p "$out/native_sort"
cp "$repo/tests/test_narval_rna_storage.nf" "$out/main.nf"
cp "$native/modules/nf-core/samtools/sort/main.nf" "$out/native_sort/main.nf"
cp "$native/modules/nf-core/samtools/sort/environment.yml" "$out/native_sort/environment.yml"
cmp "$native/modules/nf-core/samtools/sort/main.nf" "$out/native_sort/main.nf"
binds=/cvmfs
for root in /global /home /project /scratch; do [[ ! -d "$root" ]] || binds="$binds,$root"; done
cat > "$out/test.config" <<EOF
process.executor='$test_executor'
executor.cpus=4
executor.memory=6.GB
process.clusterOptions='--account=${WIGITS_SLURM_ACCOUNT:?test account required}'
process.cpus=1
process.memory=1.GB
process.time=10.min
apptainer.enabled=true
apptainer.autoMounts=true
apptainer.runOptions='-B $binds -B "\${SLURM_TMPDIR}"'
process { withName: '.*:READ_ALIGNMENT_RNA:SAMTOOLS_SORT' {
    cpus=2
    memory=2.GB
    container='$image'
    ext.prefix='sorted_test'
    ext.args='-m 1M'
    cache=false
    afterScript = { "echo RNA_SORT_CLUSTER_OPTIONS='\${task.clusterOptions}'" }
} }
EOF
export NXF_OFFLINE=true NXF_ANSI_LOG=false WIGITS_APPTAINER_MODULE=apptainer/1.3.5
export WIGITS_RUNTIME_WORKFLOW="$repo/workflow"
cd "$out"
nextflow run main.nf -c test.config --samtools_image "$image" -work-dir "$out/work" -with-trace baseline.tsv > baseline.log 2>&1
nextflow run main.nf -c test.config -c "$repo/workflow/conf/narval_rna_sort_storage.config" \
    --samtools_image "$image" -work-dir "$out/work" -resume -with-trace local.tsv > local.log 2>&1
python3 - "$out" "$WIGITS_TEST_SOURCE_SHA" "$test_executor" <<'PY'
import csv,json,sys
from pathlib import Path
out=Path(sys.argv[1]);rows=list(csv.DictReader((out/'local.tsv').open(),delimiter='\t'))
for name in ['DNA_DONE','MAKE_FIXTURE']:
    assert next(r for r in rows if r['name'].endswith(name))['status']=='CACHED',rows
row=next(r for r in rows if ':SAMTOOLS_SORT ' in r['name'])
assert row['status']=='COMPLETED' and row['exit']=='0',row
a,b=row['hash'].split('/');work=next((out/'work'/a).glob(b+'*'))
command=(work/'.command.run').read_text();log=(work/'.command.log').read_text()
if sys.argv[3]=='slurm': assert '--tmp=33792M' in command,command
assert '--tmp=33792M' in log,log
assert 'RNA_SORT_STORAGE=node_local_spill final_output=shared_workdir' in log,log
assert 'merging from' in log and '0 files' not in log,log
assert (work/'sorted_test').is_symlink()
assert (work/'sorted_test.bam').is_file() and not (work/'sorted_test.bam').is_symlink()
assert (work/'region.sorted.bam').is_symlink()
assert '-T sorted_test' in (work/'.command.sh').read_text()
(out/'observed.json').write_text(json.dumps(dict(status='PASS',source_commit=sys.argv[2],executor=sys.argv[3],workdir=str(work),unrelated_dna_cached=True,input_cached=True,local_spill=True,shared_final=True,slurm_disk_submission_tested=sys.argv[3]=='slurm',slurm_tmp_requested_mib=33792),indent=2)+'\n')
PY
work=$(python3 -c 'import json;print(json.load(open("observed.json"))["workdir"])')
apptainer exec --bind "$binds" "$image" samtools view "$work/region.sorted.bam" | LC_ALL=C sort > source.records
apptainer exec --bind "$binds" "$image" samtools view "$work/sorted_test.bam" | LC_ALL=C sort > result.records
cmp source.records result.records
[[ "$(wc -l < result.records)" == 100000 ]]
apptainer exec --bind "$binds" "$image" samtools view -H "$work/sorted_test.bam" | head -1 | grep 'SO:coordinate'
python3 - <<'PY'
import json
from pathlib import Path
p=Path('observed.json');d=json.loads(p.read_text());d.update(all_100000_records_preserved=True,coordinate_sorted=True);p.write_text(json.dumps(d,indent=2)+'\n');print(p.read_text())
PY
