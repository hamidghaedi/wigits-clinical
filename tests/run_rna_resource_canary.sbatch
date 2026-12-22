#!/usr/bin/env bash
#SBATCH --job-name=rna-resource-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:20:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4
set -u
repo=$(readlink -f "${1:?repository required}")
out=$(readlink -m "${2:?new output directory required}")
recovery="${3:-}"
resource_site="${4:-generic}"
mkdir -p "$out"
python3 - "$repo" "$out" "$recovery" "$resource_site" <<'PY'
import importlib.util,json,pathlib,sys,math
repo,out=map(pathlib.Path,sys.argv[1:3]);recovery=sys.argv[3];resource_site=sys.argv[4];inputs=out/'inputs';inputs.mkdir(exist_ok=False)
spec=importlib.util.spec_from_file_location('res',repo/'workflow/build_input_resources.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
expected={}
for sample,sizes in [('S',[6,100,40,50]),('L',[63,1633,167,299])]:
    for name,gib in zip(['R1','R2','unsorted.bam','sorted.bam','md.bam'],[sizes[0]/2,sizes[0]/2,*sizes[1:]]):
        with (inputs/(sample+'.'+name)).open('wb') as f:f.truncate(int(gib*1024**3))
    (inputs/(sample+'.bai')).write_bytes(b'x')
    for stage,gib in zip(m.RNA_RESOURCES,sizes):
        request=m.rna_allocation(stage,int(gib*1024**3))
        if resource_site=='narval' and stage=='SAMTOOLS_SORT':
            request['time_hours']=m.narval_rna_sort_time(int(gib*1024**3))['time_hours']
        expected[sample+'.'+stage+'.tsv']=request
(out/'expected.json').write_text(json.dumps(expected,indent=2)+'\n')
(out/'rna.config').write_text(m.render_rna_config())
(out/'canary.config').write_text("process.executor='local'\nprocess.maxForks=1\nexecutor.cpus=128\nexecutor.memory=1024.GB\nprocess { withName: '.*:READ_ALIGNMENT_RNA:SAMTOOLS_SORT' { scratch=false; beforeScript='' } }\n")
PY
cd "$out"
export NXF_OPTS='-Xms1g -Xmx4g' NXF_ANSI_LOG=false
recovery_args=()
if [[ -n "$recovery" ]]; then
  export WIGITS_RECOVERY_WORKFLOW="$repo/workflow"
  recovery_args=(-c "$recovery")
fi
nextflow run "$repo/tests/test_rna_resource_config.nf" -c "$out/rna.config" "${recovery_args[@]}" -c "$out/canary.config" \
    --inputs "$out/inputs" --outdir "$out/results" -work-dir "$out/work" > "$out/nextflow.log" 2>&1
python3 - "$out" <<'PY'
import json,pathlib,sys
out=pathlib.Path(sys.argv[1]);expected=json.loads((out/'expected.json').read_text());observed={}
for name,spec in expected.items():
    found=list(map(int,(out/'results'/name).read_text().split()))
    wanted=[spec[k] for k in ['cpus','memory_gb','time_hours']]
    assert found==wanted,(name,found,wanted)
    if name.endswith('.SAMTOOLS_SORT.tsv'):
        args=(out/'results'/name.replace('.SAMTOOLS_SORT.tsv','.sort_args.txt')).read_text().strip()
        assert args=='-m '+str(spec['sort_mib_per_thread'])+'M',(args,spec)
    observed[name]=found
(out/'completion.json').write_text(json.dumps(dict(status='PASS',scope='metadata-only task directive resolution under Slurm',observed=observed),indent=2)+'\n')
for p in (out/'inputs').iterdir():p.unlink()  # Only this canary's sparse synthetic files.
print(json.dumps(observed))
PY
