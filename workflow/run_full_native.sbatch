#!/usr/bin/env bash
#SBATCH --job-name=onco-full-native-head
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=4-00:00:00
set -euo pipefail
PACKAGE="$(readlink -f "${1:?execution package required}")"
RUN_ID="${2:?run ID required}"
shift 2
RUN_DIR="$(dirname "$PACKAGE")"
RESUME_RUNTIME="${WIGITS_RUNTIME_WORKFLOW:-}"
RESUME_STORAGE="${WIGITS_RESUME_STORAGE_POLICY:-}"
if [[ -n "$RESUME_STORAGE" ]]; then
    # Current per-case QC below owns this legacy adoption; suppress only the
    # historical run-level BAM event hook, not native analytical processes.
    export WIGITS_MANAGED_QC=1
fi

if [[ -f "$PACKAGE/data_management.json" ]]; then
    exec bash "$PACKAGE/workflow/run_managed_native.sh" "$PACKAGE" "$RUN_ID" "$@"
fi

if [[ -n "$RESUME_STORAGE" && -f "$RUN_DIR/state/data_management/analysis_completed.json" ]]; then
    here="${RESUME_RUNTIME:?Pinned resume runtime required}"
    py="${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}"
    export WIGITS_WORKFLOW_DIR="$here"
    if [[ -f "$RUN_DIR/state/data_management/nearline_staged.json" || -f "$RUN_DIR/state/data_management/returned.json" ]]; then
        "$py" "$here/fir_data_management.py" request-stage --run-dir "$RUN_DIR" --config "$RESUME_STORAGE"
        "$py" "$here/fir_data_management.py" wait-stage --run-dir "$RUN_DIR" --config "$RESUME_STORAGE"
    else
        bash "$here/run_data_management.sbatch" --existing "$RUN_DIR" "$RESUME_STORAGE"
    fi
    exit 0
fi

# Original FASTQs are already staged. Keep one native row per lane and size
# the libraries from the existing inputs; no BAM recovery or recovery receipts.
mkdir -p "$RUN_DIR/state"
resource_resume=()
if [[ -f "$PACKAGE/completed_alignment_cpus.json" ]]; then
    resource_resume=(--completed-alignment-cpus "$PACKAGE/completed_alignment_cpus.json")
fi
python3 "$PACKAGE/workflow/build_input_resources.py" \
    --samplesheet "$PACKAGE/samplesheet.csv" \
    --out "$RUN_DIR/state/input_resources.config" \
    --evidence "$RUN_DIR/state/input_resources.json" "${resource_resume[@]}"

if [[ -z "${WIGITS_SITE_ENV:-}" ]]; then
    export WIGITS_SITE_ENV="$PACKAGE/workflow/conf/frontenac_paths.env"
    [[ ! -f "$PACKAGE/site.env" ]] || export WIGITS_SITE_ENV="$PACKAGE/site.env"
fi
export WIGITS_WORKFLOW_DIR="$PACKAGE/workflow"
source "$WIGITS_SITE_ENV"
# A direct sbatch/site dependency belongs to this head, not its children.
unset SBATCH_DEPENDENCY
export ONCO_SOURCE="${ONCO_SOURCE:-$ONCO_SOURCE_DIR}" ONCO_REV="${ONCO_REV:-${ONCO_REFERENCE_VERSION:-3.0.0}}" ONCO_GENOME=GRCh38_hmf
site_final=()
if [[ -n "${WIGITS_FINAL_CONFIG:-}" ]]; then
    site_final=(-c "$WIGITS_FINAL_CONFIG")
fi
# Explicit Narval runtime recovery must win over the frozen shared-spill rule.
# Keep the package's scientific source, alignment hashes and other resources.
if [[ -n "$RESUME_RUNTIME" && "${WIGITS_SITE_CONFIG:-}" == */narval.config ]]; then
    site_final+=(-c "$RESUME_RUNTIME/conf/narval_runtime_recovery.config")
fi
bash "$PACKAGE/workflow/run_oncoanalyser_frontenac.sh" \
    "$RUN_ID" "$PACKAGE/samplesheet.csv" -c "$RUN_DIR/state/input_resources.config" \
    -c "$PACKAGE/workflow/conf/rna_duplicate_marking.config" "$@" "${site_final[@]}"

# The native receipt is independent of the selected downstream research work.
# Absent configuration preserves the historical native execution exactly.
if [[ -f "$PACKAGE/optional_extensions.json" || "${WIGITS_SITE_CONFIG:-}" == */narval.config ]]; then
    python3 - "$RUN_DIR/state/native_workflow_completed.json" "$RUN_ID" <<'PY'
import json, sys
from datetime import datetime, timezone
with open(sys.argv[1], 'w') as stream:
    json.dump(dict(run_id=sys.argv[2], status='COMPLETED', native_exit=0,
                   recorded_at=datetime.now(timezone.utc).isoformat()), stream, indent=2)
PY
fi
if [[ -f "$PACKAGE/optional_extensions.json" ]]; then
    # Modules loaded in the native child shell do not persist in this shell.
    set +u
    source /cvmfs/soft.computecanada.ca/config/profile/bash.sh
    module load "$NEXTFLOW_MODULE" "$APPTAINER_MODULE"
    set -u
    # A downstream failure has its own nonzero exit and status; it never erases
    # the native completion receipt or causes alignment to be repeated.
    optional_home="$PACKAGE/workflow"
    optional_args=()
    if [[ "${WIGITS_FIR_RECOVERY_SITE:-}" == fir && -n "$RESUME_RUNTIME" ]]; then
        # Select current metadata fan-out only before optional execution starts.
        # Preserve that selection on later resumes; never switch an existing cache.
        choice="$RUN_DIR/state/optional_execution_workflow.txt"
        if [[ -f "$choice" ]]; then
            optional_home="$(cat "$choice")"
        elif [[ ! -d "$RUN_DIR/extensions/.nextflow/cache" && ! -f "$RUN_DIR/extensions/logs/trace.tsv" && ! -f "$RUN_DIR/extensions/state/status.json" ]]; then
            optional_home="$RESUME_RUNTIME"
        fi
        [[ -f "$optional_home/run_optional_extensions.sh" ]] || { echo 'Pinned optional execution source is missing' >&2;exit 2; }
        [[ -f "$choice" ]] || printf '%s\n' "$optional_home" > "$choice"
        optional_args=(-c "$RESUME_RUNTIME/conf/fir_recovery_placement.config")
    fi
    bash "$optional_home/run_optional_extensions.sh" \
        "$PACKAGE/optional_extensions.json" "$RUN_DIR/extensions" "${optional_args[@]}"
fi

# Narval alone retires reproducible alignment intermediates after native and
# selected optional success, keeping final BAMs/indexes and a restart checkpoint.
# No return receipt is needed for these intermediates; final custody is unchanged.
if [[ "${WIGITS_SITE_CONFIG:-}" == */narval.config ]]; then
    cleanup_home="${RESUME_RUNTIME:-$PACKAGE/workflow}"
    if [[ -f "$cleanup_home/conf/narval_full_local.version" ]]; then
        python3 "$cleanup_home/cleanup_completed_run.py" --run-dir "$RUN_DIR" \
            --alignment-intermediates-only --apply --controller-hook "${SLURM_JOB_ID:?Narval cleanup hook requires its Slurm controller}" \
            --samtools-image "$CONTAINER_DIR/quay.io-biocontainers-samtools-1.21--h50ea8bc_0.img"
    fi
fi

# A legacy resume keeps the original scientific wrapper/resources/work/cache.
# Only after native and all selected extensions exit successfully adopt its
# completed BAM/QC products into the current login-managed storage lifecycle.
if [[ -n "$RESUME_STORAGE" ]]; then
    here="${RESUME_RUNTIME:?Pinned resume runtime required}"
    py="${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}"
    "$py" "$here/managed_native.py" native-complete --run-dir "$RUN_DIR" --config "$RESUME_STORAGE"
    "$py" "$here/managed_native.py" complete --run-dir "$RUN_DIR" --config "$RESUME_STORAGE"
    export WIGITS_WORKFLOW_DIR="$here"
    bash "$here/run_data_management.sbatch" --existing "$RUN_DIR" "$RESUME_STORAGE"
fi
