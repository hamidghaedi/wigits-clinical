#!/usr/bin/env bash
#SBATCH --job-name=narval-rna-storage-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:20:00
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
[[ "$(git -C "$native" rev-parse HEAD)" == 79cd1147dbf92665711aaf35397f66a59f305248 ]]
mkdir -p "$out/native_sort"
cp "$repo/tests/test_narval_rna_storage.nf" "$out/main.nf"
cp "$native/modules/nf-core/samtools/sort/main.nf" "$out/native_sort/main.nf"
cp "$native/modules/nf-core/samtools/sort/environment.yml" "$out/native_sort/environment.yml"
cmp "$native/modules/nf-core/samtools/sort/main.nf" "$out/native_sort/main.nf"
cat > "$out/test.config" <<EOF
process.executor='local'
executor.cpus=${SLURM_CPUS_PER_TASK}
executor.memory=6.GB
process.cpus=1
process.memory=1.GB
process.time=10.min
apptainer.enabled=true
apptainer.autoMounts=true
apptainer.runOptions='-B /global,/cvmfs -B "${SLURM_TMPDIR}"'
process { withName: '.*:READ_ALIGNMENT_RNA:SAMTOOLS_SORT' {
    cpus=2
    memory=2.GB
    container='$image'
    ext.prefix='sorted_test'
    afterScript='echo RNA_SORT_CWD=\$PWD; test -L region.sorted.bam'
} }
EOF
printf "process { withName: '.*:READ_ALIGNMENT_RNA:SAMTOOLS_SORT' { ext.args='-m 1M'; cache=false } }\n" > "$out/spill.config"
export NXF_OFFLINE=true NXF_ANSI_LOG=false WIGITS_APPTAINER_MODULE=apptainer/1.3.5
cd "$out"
nextflow run main.nf -c test.config --samtools_image "$image" -work-dir "$out/work" -with-trace baseline.tsv > baseline.log 2>&1
for mode in node shared; do
    if [[ "$mode" == node ]]; then export WIGITS_NARVAL_RNA_NODE_MAX_INPUT_GIB=2048; else export WIGITS_NARVAL_RNA_NODE_MAX_INPUT_GIB=0; fi
    nextflow run main.nf -c "$repo/workflow/conf/narval_rna_sort_storage.config" -c test.config -c spill.config \
        --samtools_image "$image" -work-dir "$out/work" -resume -with-trace "$mode.tsv" > "$mode.log" 2>&1
done
python3 - "$out" "$SLURM_TMPDIR" "$WIGITS_TEST_SOURCE_SHA" <<'PY'
import csv,json,sys
from pathlib import Path
out=Path(sys.argv[1]);workdirs={}
for mode in ['node','shared']:
 rows=list(csv.DictReader((out/(mode+'.tsv')).open(),delimiter='\t'))
 for name in ['DNA_DONE','MAKE_FIXTURE']:
  assert next(x for x in rows if x['name'].endswith(name))['status']=='CACHED',rows
 row=next(x for x in rows if ':SAMTOOLS_SORT ' in x['name']);assert row['status']=='COMPLETED' and row['exit']=='0',row
 a,b=row['hash'].split('/');work=next((out/'work'/a).glob(b+'*'));workdirs[mode]=str(work)
 log=(work/'.command.log').read_text();cwd=next(x.split('=',1)[1] for x in log.splitlines() if x.startswith('RNA_SORT_CWD='))
 if mode=='node':assert Path(cwd).is_relative_to(Path(sys.argv[2])),cwd
 else:assert Path(cwd).resolve()==work.resolve(),(cwd,work)
 assert (work/'region.sorted.bam').is_symlink()
 assert (work/'sorted_test.bam').is_file()
 assert 'RNA_SORT_STORAGE='+('node_local' if mode=='node' else 'shared_workdir') in log
(out/'observed.json').write_text(json.dumps(dict(status='PASS',source_commit=sys.argv[3],workdirs=workdirs,unrelated_dna_cached=True,fixture_cached=True,input_symlinks_preserved=True,patient_data=False),indent=2)+'\n')
PY
for mode in node shared; do
    work=$(python3 -c 'import json,sys;print(json.load(open("observed.json"))["workdirs"][sys.argv[1]])' "$mode")
    apptainer exec --bind /global "$image" samtools view "$work/region.sorted.bam" | LC_ALL=C sort > "$mode.source.records"
    apptainer exec --bind /global "$image" samtools view "$work/sorted_test.bam" | LC_ALL=C sort > "$mode.result.records"
    cmp "$mode.source.records" "$mode.result.records"
    [[ "$(wc -l < "$mode.result.records")" == 100000 ]]
    apptainer exec --bind /global "$image" samtools view -H "$work/sorted_test.bam" | head -1 | rg 'SO:coordinate'
done
python3 - <<'PY'
from pathlib import Path
import json
p=Path('observed.json');d=json.loads(p.read_text());d['all_100000_records_preserved_in_both_modes']=True;d['coordinate_sorted']=True;p.write_text(json.dumps(d,indent=2)+'\n');print(p.read_text())
PY
