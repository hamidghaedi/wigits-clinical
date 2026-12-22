#!/usr/bin/env bash
#SBATCH --job-name=upstream-compatibility
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:20:00
# Reusable source-value and ESVEE-runtime checks; no patient data or analysis.
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load apptainer/1.3.5
set -u
repo="$(readlink -f "${1:?published wrapper checkout required}")"
cache="$(readlink -f "${2:?container cache required}")"
out="$(readlink -m "${3:?new evidence directory required}")"
[[ "$(git -C "$repo" rev-parse HEAD)" == "${WIGITS_TEST_SOURCE_SHA:?pin source SHA}" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
[[ ! -e "$out/completion.json" ]]
mkdir -p "$out"
cd "$out"
for version in 5.0.1 5.0.3; do
    image="$cache/quay.io-biocontainers-hmftools-orange-${version}--hdfd78af_0.img"
    classes="$out/orange-$version"; mkdir -p "$classes"
    jar="/usr/local/share/hmftools-orange-${version}-0/orange.jar"
    apptainer exec "$image" javac --release 17 -cp "$jar" -d "$classes" \
        "$repo/workflow/overlays/orange_source_values/SourceValues.java" \
        "$repo/workflow/overlays/orange_source_values/CorrectedOrangeApplication.java" \
        "$repo/tests/SourceValuesTest.java"
    apptainer exec "$image" java -cp "$classes:$jar" org.qlmp.orange.SourceValuesTest \
        | tee "$classes/result.txt"
done
python3 - <<'PY'
from pathlib import Path
header=['##fileformat=VCFv4.2','##contig=<ID=chr1,length=1000>',
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
        '##FORMAT=<ID=VF,Number=1,Type=Integer,Description="Variant fragments">',
        '#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tT\tN']
rows=['chr1\t%d\t.\tA\tT\t100\tPASS\t.\tGT:VF\t0/1:3\t0/0:0'%n for n in range(1,101)]
Path('genotypes.vcf').write_text('\n'.join(header+rows)+'\n')
PY
image="$cache/quay.io-biocontainers-hmftools-esvee-2.0.1--hdfd78af_1.img"
jar="$(apptainer exec "$image" sh -c 'set -e; set -- /usr/local/share/hmftools-esvee-2.0.1-*/esvee.jar; [ "$#" -eq 1 ]; [ -f "$1" ]; printf "%s" "$1"')"
mkdir -p esvee
apptainer exec "$image" javac --release 17 -cp "$jar" -d "$out/esvee" "$repo/tests/EsveeGenotypeRuntimeTest.java"
apptainer exec "$image" java -cp "$out/esvee:$jar" EsveeGenotypeRuntimeTest "$out/genotypes.vcf" | tee esvee/result.txt
python3 - "$WIGITS_TEST_SOURCE_SHA" <<'PY'
import json,sys
from pathlib import Path
for version in ['5.0.1','5.0.3']:
    assert 'SourceValues tests passed: 19' in Path('orange-'+version+'/result.txt').read_text()
assert 'records=100 genotypes=200' in Path('esvee/result.txt').read_text()
Path('completion.json').write_text(json.dumps({'status':'PASS','source_commit':sys.argv[1],
 'scope':'Java overlay APIs and source-value assertions, synthetic ESVEE genotype runtime; not full-case analytical validation'},indent=2)+'\n')
PY
