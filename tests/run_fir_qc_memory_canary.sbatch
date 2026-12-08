#!/usr/bin/env bash
#SBATCH --job-name=fir-qc-memory-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:20:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
repo="$(readlink -f "${1:?published source required}")"
out="$(readlink -m "${2:?new evidence directory required}")"
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?pin published source}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
mkdir -p "$out/old/workflow/lib" "$out/old/tests" "$out/bin"
# Seed cache from the actual former released process/helper, at another source path.
git -C "$repo" show native-intake/v1.9.2:workflow/laboratory_qc.nf > "$out/old/workflow/laboratory_qc.nf"
git -C "$repo" show native-intake/v1.9.2:workflow/lib/LabQcResources.groovy > "$out/old/workflow/lib/LabQcResources.groovy"
cp "$repo/tests/fir_qc_memory_canary.nf" "$out/old/tests/fir_qc_memory_canary.nf"
python3 - "$out" <<'PY'
from pathlib import Path
import json,sys
p=Path(sys.argv[1]);(p/'reference.fa').write_text('synthetic only\n');(p/'reference.fa.fai').write_text('chr1\t100\t0\t100\t101\n')
for case,depth,size in [('A',82.5,117.8),('B',121.7,169.8),('NEW',None,0)]:
    root=p/case;root.mkdir()
    rows=[]
    samples=[('GOOD_'+str(i),48.7,89.6) for i in range(11)]+[('BAD_'+case,depth,size)] if case!='NEW' else [('NORMAL',52.1,94.1),('HIGH',82.5,117.8),('LARGE',40,129),('UNKNOWN',None,30)]
    for name,mean,gib in samples:
        bam=root/(name+'.bam');bam.write_text('synthetic, never parsed\n');bai=root/(name+'.bam.bai');bai.write_text('synthetic\n')
        summary=root/(name+'.summary.tsv');summary.write_text('MeanCoverage\n'+('unknown' if mean is None else str(mean))+'\n')
        rows.append(dict(id=name,bam_gib=gib,summary=str(summary),bam=str(bam),bai=str(bai)))
    (root/'input.json').write_text(json.dumps(dict(rows=rows,reference=str(p/'reference.fa'),fai=str(p/'reference.fa.fai'))))
(p/'base.config').write_text('''process {
 executor='local'
 maxForks=1
 beforeScript = { "printf '%s\\t%s\\t%s\\t%s\\tlegacy-test\\n' '${task.cpus}' '${task.memory.toBytes()}' '${task.time.toMillis()}' '${task.attempt}' > .wigits-qc-resources.tsv" }
}
executor.cpus=512
executor.memory=2048.GB
apptainer.enabled=false
singularity.enabled=false
docker.enabled=false
''')
(p/'bin/pbrun').write_text('''#!/usr/bin/env python3
from pathlib import Path
import sys
args=sys.argv[1:]
if '--version' in args:print('synthetic Parabricks fixture');raise SystemExit(0)
bam=args[args.index('--bam')+1]
ram=int(Path('.wigits-qc-resources.tsv').read_text().split()[1])
if Path(bam).name.startswith('BAD_') and ram<512*1024**3:raise SystemExit(255)
Path(args[args.index('--out-metrics-file')+1]).write_text('synthetic metrics only\\n')
''')
(p/'bin/sacct').write_text('''#!/usr/bin/env python3
import sys
args=sys.argv[1:]
if '--format=JobIDRaw,State,ExitCode,MaxRSS,ReqMem' not in args:raise SystemExit(1)
job=args[args.index('-j')+1]
print(job+'|OUT_OF_MEMORY|0:125||256G')
print(job+'.batch|OUT_OF_MEMORY|0:125|134209596K|')
''')
for f in (p/'bin').iterdir():f.chmod(0o755)
PY
export PATH="$out/bin:$PATH" NXF_OFFLINE=true NXF_ANSI_LOG=false NXF_SYNTAX_PARSER=v1
export WIGITS_QC_MEMORY_SITE=fir WIGITS_QC_MEMORY_WORKFLOW="$repo/workflow" WIGITS_APPTAINER_MODULE=apptainer/1.3.5
for case in A B; do
    cd "$out/$case"
    result=0
    nextflow run "$out/old/tests/fir_qc_memory_canary.nf" -lib "$out/old/workflow/lib" -c "$out/base.config" \
      --fixture_manifest "$out/$case/input.json" --outdir "$out/$case/results" \
      -work-dir "$out/$case/work" -with-trace "$out/$case/baseline.tsv" > baseline.log 2>&1 || result=$?
    [[ "$result" != 0 ]]
    python3 - "$out/$case/baseline.tsv" <<'BASELINE'
import csv,sys
from collections import Counter
rows=list(csv.DictReader(open(sys.argv[1]),delimiter='\t'))
assert Counter(r['status'] for r in rows)==dict(COMPLETED=11,FAILED=1),rows
BASELINE
    nextflow run "$repo/tests/fir_qc_memory_canary.nf" -lib "$repo/workflow/lib" -c "$out/base.config" \
      -c "$repo/workflow/conf/fir_qc_memory.config" --fixture_manifest "$out/$case/input.json" \
      --outdir "$out/$case/results" -work-dir "$out/$case/work" -resume \
      -with-trace "$out/$case/recovery.tsv" > recovery.log 2>&1
done
cd "$out/NEW"
nextflow run "$repo/tests/fir_qc_memory_canary.nf" -lib "$repo/workflow/lib" -c "$out/base.config" \
  -c "$repo/workflow/conf/fir_qc_memory.config" --fixture_manifest "$out/NEW/input.json" \
  --outdir "$out/NEW/results" -work-dir "$out/NEW/work" -with-trace "$out/NEW/trace.tsv" > run.log 2>&1
python3 - "$out" "$WIGITS_TEST_SOURCE_SHA" <<'PY'
from pathlib import Path
from collections import Counter
import csv,json,sys
p=Path(sys.argv[1]);evidence={}
for case in ['A','B']:
    root=p/case;old=list(csv.DictReader((root/'baseline.tsv').open(),delimiter='\t'));rows=list(csv.DictReader((root/'recovery.tsv').open(),delimiter='\t'))
    assert Counter(r['status'] for r in old)==dict(COMPLETED=11,FAILED=1),old
    assert Counter(r['status'] for r in rows)==dict(CACHED=11,FAILED=1,COMPLETED=1),rows
    old_good={r['name']:r['hash'] for r in old if r['status']=='COMPLETED'}
    assert {r['name']:r['hash'] for r in rows if r['status']=='CACHED'}==old_good
    for r in rows:
        if '(BAD_' not in r['name']:continue
        paths=list((root/'work').glob(r['hash']+'*'));assert len(paths)==1
        cpu,ram,millis,attempt,policy=(paths[0]/'.wigits-qc-resources.tsv').read_text().split()
        assert int(cpu)==32 and int(ram)==(256 if r['status']=='FAILED' else 512)*1024**3
        assert int(millis)==(118 if case=='A' else 170)*60000
        evidence[case+'_'+r['status']]=dict(cpus=int(cpu),gib=int(ram)//1024**3,attempt=int(attempt),policy=policy)
rows=list(csv.DictReader((p/'NEW/trace.tsv').open(),delimiter='\t'))
for r in rows:
    assert r['status']=='COMPLETED'
    paths=list((p/'NEW/work').glob(r['hash']+'*'));values=(paths[0]/'.wigits-qc-resources.tsv').read_text().split()
    expected=96 if '(NORMAL)' in r['name'] else 256
    assert int(values[1])==expected*1024**3,(r,values)
(p/'completion.json').write_text(json.dumps(dict(status='PASS',source_commit=sys.argv[2],successful_old_tasks_cached=22,each_failed_tumour_retry='256GiB then512GiB',allocations=evidence,low_load_normal_preserved=True,science_commands='actual published LAB_WGS_METRICS imported unchanged',scope='synthetic BAM placeholders, pbrun/accounting fixtures inside Slurm; no patient scan or Fir job submission'),indent=2)+'\n')
print((p/'completion.json').read_text())
PY
