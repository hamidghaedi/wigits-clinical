#!/usr/bin/env bash
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:20:00
# Regional real-read tool fixture; never modify the source BAM or call aligners.
set -eo pipefail
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load apptainer/1.3.5
export APPTAINER_BINDPATH=/global/project,/global/scratch
set -u
bam="${1:?source indexed RNA BAM}";region="${2:?small genomic region}";out="${3:?separate scratch fixture directory}";images="${4:?existing container directory}"
mkdir -p "$out"
apptainer exec "$images/samtools-1.22.1--h96c455f_0.sif" samtools view -P -b -o "$out/region.bam" "$bam" "$region"
apptainer exec "$images/samtools-1.22.1--h96c455f_0.sif" samtools sort -@ 4 -o "$out/region.sorted.bam" "$out/region.bam"
apptainer exec "$images/samtools-1.22.1--h96c455f_0.sif" samtools index "$out/region.sorted.bam"
apptainer exec "$images/samtools-1.22.1--h96c455f_0.sif" samtools collate -u -O "$out/region.sorted.bam" |
  apptainer exec "$images/samtools-1.22.1--h96c455f_0.sif" samtools fastq -@ 2 -n \
  -1 "$out/read_R1.fastq.gz" -2 "$out/read_R2.fastq.gz" -0 /dev/null -s /dev/null -
printf '%s\n' 'Tool-only fixture. FASTQs recovered from a regional RNA BAM; not original sequencer quality or a patient QC report.' > "$out/fixture_scope.txt"
