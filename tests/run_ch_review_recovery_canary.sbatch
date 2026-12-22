#!/usr/bin/env bash
#SBATCH --job-name=ch-review-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:20:00
set -euo pipefail
repo="$(readlink -f "${1:?published checkout required}")"
out="$(readlink -m "${2:?new evidence directory required}")"
real_inputs="${3:-}"
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?Pin published source SHA}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" && ! -e "$out/completion.json" ]]
set +u
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
mkdir -p "$out"
python3 - "$repo" "$out" <<'PY'
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1])/'tests'))
from ch_review_fixture import fixture
f=fixture(Path(sys.argv[2])/'fixture')
Path(sys.argv[2],'fixture.json').write_text(json.dumps({k:str(v) for k,v in f.items() if k!='plan'},indent=2)+'\n')
PY
run="$out/fixture/run"
recovery="$run/extensions/recovery/test/ch-review"
export WIGITS_EXTENSIONS_ENTRY=REVIEW_EXISTING_CH
export WIGITS_CH_REVIEW_SOURCE="$run/extensions/work/source/blood_ch"
export WIGITS_EXTENSIONS_PRIOR_RESULTS="$run/extensions/results"
export WIGITS_EXTENSIONS_SITE_CONFIG="$repo/workflow/conf/frontenac.config"
unset WIGITS_MONITORING_CONFIG
bash "$repo/workflow/run_optional_extensions.sh" "$run/package/optional_extensions.json" "$recovery" \
  --case_id SYNTHETIC_CH --existing_ch "$WIGITS_CH_REVIEW_SOURCE"
python3 "$repo/workflow/ch_review_recovery.py" adopt --run-dir "$run" --recovery "$recovery"
python3 - "$repo" "$out" "$real_inputs" <<'PY'
import csv,hashlib,json,sys,shutil
from pathlib import Path
repo,out=map(Path,sys.argv[1:3]);sys.path.insert(0,str(repo/'workflow'))
import ch_review_recovery as recovery
trace=list(csv.DictReader((out/'fixture/run/extensions/recovery/test/ch-review/logs/trace.tsv').open(),delimiter='\t'))
assert len(trace)==1 and trace[0]['process'].split(':')[-1]=='BLOOD_CH_REVIEW',trace
assert trace[0]['status']=='COMPLETED' and trace[0]['exit']=='0',trace
combined=recovery.load(out/'fixture/run/extensions/state/status.json')['cases'][0]
assert all(combined[x]['status']=='COMPLETED' for x in ('blood_ch','rna_neoantigens'))
record=dict(status='PASS',source_commit=__import__('os').environ['WIGITS_TEST_SOURCE_SHA'],
 nextflow_processes=[t['process'] for t in trace],native_rerun=False,callers_rerun=False,rna_rerun=False)
if sys.argv[3]:
    inputs=Path(sys.argv[3]);source=out/'existing_case_source';source.mkdir();(source/'pave').mkdir()
    names=['KQ0125.chip_variants.tsv','KQ0125.chip_summary.json','ch_source_plan.json',
           'KQ0125.chip.annotated.vcf.gz','KQ0125-2023-AAEU-DNA.purple.purity.tsv','original_optional_extensions.json']
    identities={n:hashlib.sha256((inputs/n).read_bytes()).hexdigest() for n in names}
    for n in names:
        assert (inputs/n).stat().st_size<2*1024**2
        target=source/'source_plan.json' if n=='ch_source_plan.json' else source/'pave'/n if n.endswith('.vcf.gz') else source/n
        shutil.copy2(inputs/n,target)
    for n in ('status.json','commands.json'):shutil.copy2(inputs/n,source/n)
    plan=recovery.review_plan(recovery.load(inputs/'original_optional_extensions.json'),source)
    recovery.run_review(plan,source,inputs/'KQ0125-2023-AAEU-DNA.purple.purity.tsv',out/'existing_case_preview')
    result=recovery.load(out/'existing_case_preview/status.json');assert result['status']=='COMPLETED' and result['variants_reviewed']==77
    original=list(csv.DictReader((source/'KQ0125.chip_variants.tsv').open(),delimiter='\t'))
    reviewed=list(csv.DictReader((out/'existing_case_preview/KQ0125.chip_review.tsv').open(),delimiter='\t'))
    keys=('case','gene','chrom','pos','ref','alt','classification','confidence_band')
    assert [[r.get(k,'') for k in keys] for r in original]==[[r.get(k,'') for k in keys] for r in reviewed]
    assert identities=={n:hashlib.sha256((inputs/n).read_bytes()).hexdigest() for n in names}
    record['existing_case_variants_reviewed']=len(reviewed);record['existing_curation_unchanged']=True
(out/'completion.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps(record,indent=2))
PY
