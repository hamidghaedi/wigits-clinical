#!/usr/bin/env bash
#SBATCH --job-name=fir-walltime-canary
#SBATCH --account=def-hpcg6049_cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:20:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4
set -u
repo=$(readlink -f "${1:?published source}")
out=$(readlink -m "${2:?new test directory}")
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?source SHA}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
mkdir "$out"
export NXF_OFFLINE=true NXF_ANSI_LOG=false PYTHONDONTWRITEBYTECODE=1
python3 - "$repo" "$out" <<'PY'
import importlib.util,json,sys
from pathlib import Path
repo,out=map(Path,sys.argv[1:]);spec=importlib.util.spec_from_file_location('r',repo/'workflow/build_input_resources.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
rows=[dict(role=r,sample_id=r,read_pairs=None,input_bytes=n*1024**3) for r,n in [('normal',100),('tumor',240)]]
base=m.plan(rows); redux=m.redux_plan(rows)
(out/'old.config').write_text(m.render_config(base,redux))
m.apply_fir_walltimes(base,redux)
(out/'new.config').write_text(m.render_config(base,redux,walltime_policy=m.FIR_WALLTIME_POLICY))
(out/'expected.json').write_text(json.dumps(dict(SAGE_SOMATIC=base['SAGE_SOMATIC'],REDUX=redux['tumor'])))
(out/'local.config').write_text("process.executor='local'\nexecutor.cpus=128\nexecutor.memory=1024.GB\n")
# A second fixture deliberately omits resource interpolation from its command;
# resource directives must not invalidate previously completed scientific commands.
s=(repo/'tests/fir_walltime_canary.nf').read_text()
a=s.index('    script:');b=s.index('\n}',a)
# Replace both scripts with stable commands for the cache-preservation test.
import re
s=re.sub(r'    script:\n    """.*?    """', '    script:\n    """\n    echo stable > ${meta.sample_id}.allocation.tsv\n    """',s,count=2,flags=re.S)
(out/'cache.nf').write_text(s)
PY
cd "$out"
nextflow run cache.nf -c old.config -c local.config --mode cache -work-dir "$out/cache-work" -with-trace before.tsv > before.log 2>&1
nextflow run cache.nf -c new.config -c local.config --mode cache -work-dir "$out/cache-work" -resume -with-trace after.tsv > after.log 2>&1
nextflow run "$repo/tests/fir_walltime_canary.nf" -c new.config -c local.config --mode retry -work-dir "$out/retry-work" -with-trace retry.tsv > retry.log 2>&1
python3 - "$out" "$WIGITS_TEST_SOURCE_SHA" <<'PY'
import csv,json,math,sys
from pathlib import Path
out=Path(sys.argv[1]);after=list(csv.DictReader((out/'after.tsv').open(),delimiter='\t'))
assert len(after)==3 and all(r['status']=='CACHED' for r in after),after
expected=json.loads((out/'expected.json').read_text());trace=list(csv.DictReader((out/'retry.tsv').open(),delimiter='\t'));observed=[]
for stage,want in expected.items():
    rows=[r for r in trace if r['name']==stage]
    assert len(rows)==2,rows
    allocations=[]
    for row in rows:
        a,b=row['hash'].split('/');work=next((out/'retry-work'/a).glob(b+'*'))
        allocations.append([int(x) for x in next(work.glob('*.allocation.tsv')).read_text().split()])
    base=want['time_hours'];assert allocations==[[1,base,want['cpus'],want['memory_gb']],[2,math.ceil(base*1.5),want['cpus'],want['memory_gb']]],allocations
    assert [r['status'] for r in rows]==['FAILED','COMPLETED'],rows
    observed.append(dict(stage=stage,allocations=allocations))
result=dict(status='PASS',source_commit=sys.argv[2],cached_tasks=len(after),observed=observed,
    scope='real Nextflow directive resolution in published-source Slurm allocation; nested local executor',
    analytical_tools_or_patient_payloads_used=False,full_patient_runtime_benchmarked=False)
(out/'observed.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
PY
