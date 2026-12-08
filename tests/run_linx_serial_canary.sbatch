#!/usr/bin/env bash
#SBATCH --job-name=linx-serial-canary
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:10:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4
set -u
repo="$(readlink -f "${1:?published source required}")"
out="$(readlink -m "${2:?new canary output directory required}")"
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?pin source SHA}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
mkdir -p "$out"
python3 - "$repo" "$out" <<'PY'
import importlib.util,sys
from pathlib import Path
repo,out=map(Path,sys.argv[1:]);s=importlib.util.spec_from_file_location('resources',repo/'workflow/build_input_resources.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
libraries=[dict(role=role,sample_id=role,read_pairs=500000000) for role in ['tumor','normal']]
p=m.plan(libraries)
assert p['LINX_VISUALISER']['cpus']==1,p
assert p['SAGE_SOMATIC']['cpus']==64 and p['ESVEE']['cpus']==64,p
assert all(v['cpus']==64 for v in m.redux_plan(libraries).values())
(out/'fresh.config').write_text(m.render_config(p,m.redux_plan(libraries)))
p['LINX_VISUALISER']['cpus']=64
(out/'frozen.config').write_text(m.render_config(p,m.redux_plan(libraries)))
PY
printf "process { withName: '.*:LINX_PLOTTING:LINX_VISUALISER' { memory=1.GB; time=1.min } }\n" > "$out/canary_limits.config"
export NXF_OFFLINE=true NXF_ANSI_LOG=false
cd "$out"
for mode in fresh recovery; do
    mkdir "$out/$mode"
    if [[ "$mode" == fresh ]]; then cfg=( -c "$out/fresh.config" ); else cfg=( -c "$out/frozen.config" -c "$repo/workflow/conf/linx_visualisation_serial.config" ); fi
    nextflow run "$repo/tests/test_linx_serial_config.nf" "${cfg[@]}" -c "$out/canary_limits.config" \
        --outdir "$out/$mode/results" -work-dir "$out/$mode/work" \
        -with-trace "$out/$mode/trace.tsv" > "$out/$mode/stdout.txt" 2> "$out/$mode/stderr.txt"
done
python3 - "$out" "$WIGITS_TEST_SOURCE_SHA" <<'PY'
import csv,json,sys
from pathlib import Path
out=Path(sys.argv[1])
for mode in ['fresh','recovery']:
 rows=list(csv.DictReader((out/mode/'trace.tsv').open(),delimiter='\t'))
 assert len(rows)==1 and rows[0]['status']=='COMPLETED' and rows[0]['exit']=='0',rows
 assert (out/mode/'results/resources.txt').read_text().strip()=='1'
(out/'completion.json').write_text(json.dumps(dict(status='PASS',source_commit=sys.argv[2],fresh_linx_cpus=1,frozen_recovery_linx_cpus=1,paired_callers_cpus=64,redux_cpus=64,patient_analysis_submitted=False),indent=2)+'\n')
print((out/'completion.json').read_text())
PY
