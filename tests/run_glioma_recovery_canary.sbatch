#!/usr/bin/env bash
#SBATCH --job-name=glioma-recovery-canary
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:25:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load StdEnv/2023 nextflow/26.04.4 apptainer/1.3.5 samtools/1.22.1
set -u
export NXF_SYNTAX_PARSER=v1
src="$(readlink -f "${1:?published source checkout}")"
out="$(readlink -m "${2:?validation output}")"
test "$(git -C "$src" rev-parse HEAD)" = "${WIGITS_TEST_SOURCE_SHA:?published commit required}"
mkdir -p "$out"
cd "$out"
python3 - "$out/fixture.sam" <<'PY'
from pathlib import Path
import sys
Path(sys.argv[1]).write_text('@HD\tVN:1.6\tSO:coordinate\n@SQ\tSN:chr1\tLN:1000\n'
    'read1\t99\tchr1\t1\t60\t4M\t=\t20\t23\tACGT\tHHHH\n'
    'read1\t147\tchr1\t20\t60\t4M\t=\t1\t-23\tACGT\tHHHH\n')
PY
samtools view -b -o "$out/fixture.bam" "$out/fixture.sam"
nextflow run "$src/tests/integration/check_fastq_recovery_resources.nf" \
  --workflow_dir "$src/workflow" --out "$out/resource_policy.json"
nextflow run "$src/workflow/recover_fastqs.nf" \
  -c "$src/workflow/conf/fastq_recovery_frontenac.config" \
  --bam "$out/fixture.bam" --sample SYNTHETIC --outdir "$out/recovered" \
  --recovery_cpus 4 --recovery_memory_gb 2 --recovery_hours 1 \
  -with-trace "$out/trace.tsv"
python3 - "$out" <<'PY'
import json, sys
from pathlib import Path
p=Path(sys.argv[1]);a=json.loads((p/'recovered/resource_allocation.json').read_text())
assert (a['cpus'],a['memory_gb'],a['hours']) == (4,2,1)
assert json.loads((p/'recovered/completion.json').read_text())['status']=='RECOVERED'
(p/'observed.json').write_text(json.dumps(dict(status='PASS',single_pass_basic_recovery=True,
    resource_policy=json.loads((p/'resource_policy.json').read_text()),actual_recovery=a),indent=2)+'\n')
PY
