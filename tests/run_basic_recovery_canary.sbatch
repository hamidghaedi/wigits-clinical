#!/usr/bin/env bash
#SBATCH --job-name=basic-fastq-recovery-test
#SBATCH --account=def-hpcg6049_cpu
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --time=00:20:00
set -eo pipefail
release="${1:?published source required}"
test_root="${2:?new scratch test directory required}"
mkdir "$test_root"
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load StdEnv/2023 samtools/1.22.1 nextflow/26.04.4
set -u
python_bin=/global/software/python/anaconda3-2024.06-1/bin/python3
"$python_bin" - "$test_root" <<'PY'
from pathlib import Path
import sys
root=Path(sys.argv[1])
lines=['@HD\tVN:1.6\tSO:unsorted','@SQ\tSN:chr1\tLN:1000']
for name,flags in [('mapped',(99,147)),('unmapped',(77,141)),('duplicate',(1123,1171))]:
    for flag in flags:
        unmapped=bool(flag&4)
        lines.append('\t'.join(map(str,[name,flag,'*' if unmapped else 'chr1',0 if unmapped else 1,0 if unmapped else 60,'*' if unmapped else '4M','*' if unmapped else '=',0 if unmapped else 1,0,'ACGT','IIII','OQ:Z:HHHH'])))
(root/'fixture.sam').write_text('\n'.join(lines)+'\n')
PY
samtools view -b -o "$test_root/fixture.bam" "$test_root/fixture.sam"
cd "$test_root"
nextflow run "$release/workflow/recover_fastqs.nf" \
    -c "$release/workflow/conf/fastq_recovery_frontenac.config" \
    --bam "$test_root/fixture.bam" --sample fixture --outdir "$test_root/published" \
    --python "$python_bin" -with-trace "$test_root/trace.tsv"
"$python_bin" - "$test_root" <<'PY'
import gzip,json,sys
from pathlib import Path
r=Path(sys.argv[1]);a=gzip.open(r/'published/fixture.full_R1.fastq.gz','rt').read();b=gzip.open(r/'published/fixture.full_R2.fastq.gz','rt').read()
assert len(a.splitlines())==len(b.splitlines())==12
assert all(name in a and name in b for name in ('@mapped','@unmapped','@duplicate'))
assert 'HHHH' in a and 'IIII' not in a
d=json.loads((r/'published/completion.json').read_text());assert d['verification']=='basic' and d['read_pairs'] is None
assert 'flagstat' not in (r/'published/commands.log').read_text()
print('PASS: real Nextflow recovery retained mapped/unmapped/duplicate pairs and OQ; no full rescans.')
PY
