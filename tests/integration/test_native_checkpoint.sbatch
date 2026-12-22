#!/usr/bin/env bash
#SBATCH --account=def-hpcg6049_cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --time=1:00:00
set -eo pipefail
repo="$(readlink -f "${1:?published workflow source}")";out="$(readlink -m "${2:?test output root}")"
source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
module load nextflow/26.04.4 apptainer/1.3.5
set -u
export PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME SBATCH_DEPENDENCY
mkdir -p "$out"
python3 - "$repo" "$out" <<'PY'
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1])/'tests'))
from test_fir_data_management import StorageTests
import fir_data_management as dm
import managed_native as native
f=StorageTests();f.setUp()
# Keep this synthetic fixture until the scheduler test has consumed it.
out=Path(sys.argv[2]);root=Path(f.tmp.name)
f.tmp._finalizer.detach()
site=root/'site.json';dm.save(site,dict(native_source='/global/project/hpcg6049/somatic_pipeline/software/oncoanalyser/3.0.0-qlmp.2.2-lab-qc-5dfd890356ec'))
f.cfg['site_config']=str(site)
result=native.prepare_source(f.run,f.cfg)
# Source hook must restore measured QC at the RNA boundary, with no caller edit.
star=root/'rna.Log.final.out';star.write_text('Number of input reads | 100\nUniquely mapped reads % | 90%\n')
mark=root/'rna.metrics';mark.write_text('## METRICS CLASS\tpicard.sam.DuplicationMetrics\nLIBRARY\tREAD_PAIRS_EXAMINED\tREAD_PAIR_DUPLICATES\tPERCENT_DUPLICATION\nRNA\t100\t10\t0.1\n')
rna=root/'rna_qc.json';dm.save(rna,{'KQ0001':dict(star=str(star),markduplicates=str(mark))})
dm.save(out/'fixture.json',dict(root=str(root),source=result['source'],input=str(dm.state(f.run)/'restart.csv'),rna_qc=str(rna)))
PY
source_dir="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["source"])' "$out/fixture.json")"
input="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["input"])' "$out/fixture.json")"
export WIGITS_RESTART_RNA_QC="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["rna_qc"])' "$out/fixture.json")"
export WIGITS_SLURM_ACCOUNT=def-hpcg6049_cpu WIGITS_APPTAINER_MODULE=apptainer/1.3.5
export WIGITS_CONTAINER_DIR=/global/project/hpcg6049/somatic_pipeline/containers/NXF_SINGULARITY_CACHEDIR
export NXF_APPTAINER_CACHEDIR="$WIGITS_CONTAINER_DIR" NXF_SINGULARITY_CACHEDIR="$WIGITS_CONTAINER_DIR" NXF_ANSI_LOG=false
unset WIGITS_LAB_QC_CONFIG
cd "$out"
nextflow run "$source_dir" -profile apptainer \
  -c "$repo/workflow/conf/frontenac.config" \
  -c /global/project/hpcg6049/somatic_pipeline/data/references/oncoanalyser/3.0.0/reference_data.config \
  --mode wgts --genome GRCh38_hmf --input "$input" --outdir "$out/results" \
  --processes_manual alignment,redux,bamtools --validate_params false \
  -work-dir "$out/work" -with-trace "$out/trace.txt"
python3 - "$out" <<'PY'
import csv,json,sys
from pathlib import Path
p=Path(sys.argv[1]);rows=list(csv.DictReader((p/'trace.txt').open(),delimiter='\t'))
assert not rows,rows
(p/'checkpoint_test.json').write_text(json.dumps(dict(status='PASS',native_tasks=0,source='oncoanalyser3.0.0 native existing-output intake with managed RNA-QC hook',fixture='synthetic BAM paths, no FASTQ inputs; no payload readers'),indent=2)+'\n')
PY
