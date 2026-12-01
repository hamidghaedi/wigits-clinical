#!/usr/bin/env bash
#SBATCH --job-name=rna-sort-local-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:25:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
repo=$(readlink -f "${1:?source repository}")
out=$(readlink -m "${2:?new canary output}")
native=$(readlink -f "${3:?pinned native source}")
bam=$(readlink -f "${4:?tiny regional BAM fixture}")
image=$(readlink -f "${5:?native samtools image}")
mkdir -p "$out/native_sort"
cp "$repo/tests/test_rna_sort_native.nf" "$out/main.nf"
cp "$native/modules/nf-core/samtools/sort/main.nf" "$out/native_sort/main.nf"
cp "$native/modules/nf-core/samtools/sort/environment.yml" "$out/native_sort/environment.yml"
cmp "$native/modules/nf-core/samtools/sort/main.nf" "$out/native_sort/main.nf"
cat > "$out/test.config" <<EOF
process.executor='local'
process.cpus=1
process.memory=1.GB
process.time=10.min
apptainer.enabled=true
apptainer.autoMounts=true
apptainer.runOptions='-B /global,/cvmfs -B "${SLURM_TMPDIR}"'
process {
  withName: '.*:READ_ALIGNMENT_RNA:SAMTOOLS_SORT' {
    cpus=2
    memory=2.GB
    time=10.min
    container='$image'
    ext.prefix='sorted_test'
    afterScript='echo RNA_SORT_CWD=\$PWD; test -L region.sorted.bam'
  }
}
EOF
printf "process { withName: '.*:READ_ALIGNMENT_RNA:SAMTOOLS_SORT' { ext.args='-m 1M' } }\n" > "$out/spill.config"
cd "$out"
export NXF_OPTS='-Xms1g -Xmx4g' NXF_ANSI_LOG=false
nextflow run main.nf -c test.config --bam "$bam" -work-dir "$out/work" -with-trace baseline.tsv > baseline.log 2>&1
nextflow run main.nf -c "$repo/workflow/conf/rna_sort_local.config" -c test.config -c spill.config --bam "$bam" -work-dir "$out/work" -resume -with-trace local.tsv > local.log 2>&1
python3 - "$out" "$SLURM_TMPDIR" <<'PY'
import csv,json,pathlib,sys
out=pathlib.Path(sys.argv[1]);rows=list(csv.DictReader((out/'local.tsv').open(),delimiter='\t'))
assert next(r for r in rows if r['name'].endswith('DNA_DONE'))['status']=='CACHED',rows
sort=next(r for r in rows if ':SAMTOOLS_SORT ' in r['name'])
assert sort['status']=='COMPLETED',sort
prefix,suffix=sort['hash'].split('/')
work=next((out/'work'/prefix).glob(suffix+'*'))
command=(work/'.command.run').read_text();log=(work/'.command.log').read_text()
assert 'RNA_SORT_CWD='+sys.argv[2]+'/' in log,log
assert (work/'versions.yml').is_file()
assert (work/'sorted_test.bam').is_file()
assert (work/'region.sorted.bam').is_symlink()
assert '-m 1M' in (work/'.command.sh').read_text()
assert 'nxf_mktemp' in command and 'nxf_unstage_outputs' in command
(out/'observed.json').write_text(json.dumps(dict(status='PASS',sort_work=str(work),dna_cached=True,node_local=True,input_symlink=True),indent=2)+'\n')
PY
work=$(python3 -c 'import json; print(json.load(open("observed.json"))["sort_work"])')
apptainer exec --bind /global "$image" samtools view "$bam" | LC_ALL=C sort > source.records
apptainer exec --bind /global "$image" samtools view "$work/sorted_test.bam" | LC_ALL=C sort > result.records
cmp source.records result.records
apptainer exec --bind /global "$image" samtools view -H "$work/sorted_test.bam" | awk 'NR==1' | rg 'SO:coordinate'
python3 - <<'PY'
import json,pathlib
p=pathlib.Path('observed.json');r=json.loads(p.read_text());r['all_records_preserved']=True;r['coordinate_sorted']=True;p.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
PY
