#!/usr/bin/env bash
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --time=1-00:00:00
#SBATCH --job-name=rna-lab-qc
set -eo pipefail
here="${WIGITS_WORKFLOW_DIR:?Set the published workflow directory}"
source "${WIGITS_SITE_ENV:-$here/conf/frontenac_paths.env}"
[[ "${WIGITS_SITE_CONFIG:-}" != */narval.config ]] || export NXF_OFFLINE=true
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load "$NEXTFLOW_MODULE" "$APPTAINER_MODULE"
set -u
input="$(readlink -f "${1:?RNA manifest}")";out="$(readlink -m "${2:?execution directory}")";shift 2
mkdir -p "$out/logs";cd "$out"
readarray -t images < <(python3 - "$input" <<'PY'
import json,sys
c=json.load(open(sys.argv[1]))['containers']
for k in ('fastp_image','falco_image','rseqc_image','samtools_image','multiqc_image'):print(c[k])
PY
)
export NXF_SYNTAX_PARSER=v1 NXF_ANSI_LOG=false
export NXF_APPTAINER_CACHEDIR="$CONTAINER_DIR" NXF_SINGULARITY_CACHEDIR="$CONTAINER_DIR"
nextflow run "$here/rna_laboratory_qc.nf" -entry LAB_RNA_QC \
  -c "${WIGITS_SITE_CONFIG:-$here/conf/frontenac.config}" \
  --manifest "$input" --outdir "$out/results" --release_commit "$(git -C "$here" rev-parse HEAD)" \
  --fastp_image "${images[0]}" --falco_image "${images[1]}" --rseqc_image "${images[2]}" \
  --samtools_image "${images[3]}" --multiqc_image "${images[4]}" \
  -work-dir "$out/work" -with-trace "$out/execution_trace.txt" -resume "$@"
