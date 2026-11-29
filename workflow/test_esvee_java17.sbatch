#!/usr/bin/env bash
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=00:15:00
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load apptainer/1.3.5
set -u
image="${1:?existing ESVEE image}";vcf="${2:?small existing raw VCF}";out="${3:?new output directory}"
source_dir="${4:?published workflow directory}";index="${5:-}"
jdk=/cvmfs/soft.computecanada.ca/easybuild/software/2023/x86-64-v3/Core/java/17.0.21
roots=()
for root in /global /home /project /scratch /cvmfs; do
  [[ ! -d "$root" ]] || roots+=("$root")
done
bind_roots="$(IFS=,;printf '%s' "${roots[*]}")"
mkdir -p "$out"
apptainer exec --cleanenv --bind "$bind_roots" --bind "$jdk:/opt/wigits-jdk17:ro" "$image" \
  bash -c '
    set -euo pipefail
    source_dir=$1; vcf=$2; out=$3; index=$4
    jar=/usr/local/share/hmftools-esvee-2.0.1-0/esvee.jar
    java --version > "$out/original-java.txt" 2>&1
    /opt/wigits-jdk17/bin/java --version > "$out/recovery-java.txt" 2>&1
    javap -l -c -cp "$jar" com.hartwig.hmftools.esvee.depth.UnmappedRegionDepth > "$out/depth-bytecode.txt"
    mkdir -p "$out/classes"
    /opt/wigits-jdk17/bin/javac --release 17 -cp "$jar" -d "$out/classes" "$source_dir/../tests/EsveeGenotypeRuntimeTest.java"
    java -Xmx2g -cp "$out/classes:$jar" EsveeGenotypeRuntimeTest "$vcf" > "$out/original-parser.log" 2>&1
    /opt/wigits-jdk17/bin/java -Xmx4g -cp "$out/classes:$jar" EsveeGenotypeRuntimeTest "$vcf" ${index:+"$index"} > "$out/recovery-parser.log" 2>&1
  ' bash "$source_dir" "$vcf" "$out" "$index"
apptainer exec --cleanenv --bind "$bind_roots" --bind "$jdk:/opt/wigits-jdk17:ro" \
  --bind "$source_dir/esvee_java17.sh:/usr/local/bin/java:ro" "$image" esvee -Xmx1g -version > "$out/esvee-version.log" 2>&1
grep -q 'Esvee version 2.0.1' "$out/esvee-version.log"
grep -q '17.0.21' "$out/recovery-java.txt"
printf '%s\n' PASS > "$out/_SUCCESS"
