#!/usr/bin/env bash
# Owner-operated submission of a prepared original-FASTQ native case.
set -euo pipefail
manifest= config= controller_time= dependency= blood_ch=false resume=false
existing_ch=
controller=slurm monitor=false task_config= fir_recovery=false star_min_hours=12 recovery_nodes=fc30622,fc30628
MONITOR_SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
entry=native original_run= recovery_workflow= existing_predictions= existing_export= storage_policy=
while (($#)); do
    case "$1" in
        --fir-recovery) fir_recovery=true; shift ;;
        --star-min-hours) star_min_hours="${2:?STAR minimum hours required}"; shift 2 ;;
        --recovery-exclude-nodes) recovery_nodes="${2:?literal Fir nodes required}"; shift 2 ;;
        --monitor) monitor=true; shift ;;
        --task-config) task_config="${2:?recovery task config required}"; shift 2 ;;
        --controller) controller="${2:?slurm or login required}"; shift 2 ;;
        --manifest) manifest="${2:?CSV required}"; shift 2 ;;
        --config) config="${2:?site.env required}"; shift 2 ;;
        --existing-ch) existing_ch="${2:?Existing completed CH call directory required}"; shift 2 ;;
        --entry) entry="${2:?native, optional, ch-review, neo-prepare, neo-predict or neo-review required}"; shift 2 ;;
        --run-dir) original_run="${2:?original native run root required}"; shift 2 ;;
        --workflow-dir) recovery_workflow="${2:?pinned workflow directory required}"; shift 2 ;;
        --storage-policy) storage_policy="${2:?storage policy JSON required}"; shift 2 ;;
        --existing-export) existing_export="${2:?prepared export directory required}"; shift 2 ;;
        --existing-predictions) existing_predictions="${2:?completed prediction directory required}"; shift 2 ;;
        --dependency) dependency="${2:?Slurm dependency required}"; shift 2 ;;
        --controller-time) controller_time="${2:?Slurm walltime required}"; shift 2 ;;
        --blood-ch) blood_ch=true; shift ;;
        --resume) resume=true; shift ;;
        -h|--help)
            echo 'Usage: run_native_fir.sh [--task-config recovery.config with --resume] --manifest samplesheet.csv --config site.env [--dependency TYPE:JOBID] [--controller-time D-HH:MM:SS] [--blood-ch] [--resume] [--monitor] [--controller slurm|login]'
            echo 'Or: run_native_fir.sh --entry optional|ch-review|neo-prepare|neo-predict|neo-review --run-dir ORIGINAL_RUN --workflow-dir PINNED_WORKFLOW [--existing-export DIR] [--existing-predictions DIR] [--existing-ch DIR] [--dependency TYPE:JOBID] [--controller-time D-HH:MM:SS] [--resume]'
            echo 'Native recovery: --resume --run-dir ORIGINAL_RUN --workflow-dir PINNED_WORKFLOW [--storage-policy POLICY] [--task-config CONFIG]'
            echo 'Fir alignment recovery: --resume --workflow-dir PINNED_WORKFLOW --fir-recovery [--star-min-hours 12] [--recovery-exclude-nodes fc30622,fc30628]'
            exit 0 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done
case "$entry" in
    native)
        [[ -z "$existing_predictions$existing_export$existing_ch" ]] || { echo 'Optional inputs require an optional entry' >&2; exit 2; }
        if [[ -n "$original_run" ]]; then
            [[ "$resume" == true && -z "$manifest$config" ]] || { echo 'Native --run-dir requires --resume and reuses its frozen package' >&2;exit 2; }
            original_run="$(readlink -f "$original_run")"
            manifest="$original_run/package/samplesheet.csv";config="$original_run/package/site.env"
        fi
        [[ -z "$recovery_workflow$storage_policy" || "$resume" == true ]] || { echo 'Native runtime/storage overrides require --resume' >&2;exit 2; }
        [[ -z "$storage_policy" || -n "$recovery_workflow" ]] || { echo '--storage-policy requires explicit --workflow-dir' >&2;exit 2; }
        manifest="$(readlink -f "${manifest:?Use --manifest}")"
        config="$(readlink -f "${config:?Use --config}")" ;;
    optional|neo-prepare|neo-predict|neo-review|ch-review)
        [[ -z "$storage_policy" ]] || { echo '--storage-policy is for native resumes' >&2;exit 2; }
        [[ -z "$manifest$config" && "$blood_ch" == false ]] || { echo 'Optional entries reuse --run-dir package/site.env and options' >&2; exit 2; }
        original_run="$(readlink -f "${original_run:?Use --run-dir}")"
        recovery_workflow="$(readlink -f "${recovery_workflow:?Use --workflow-dir for the new pinned source}")"
        config="$original_run/package/site.env"
        if [[ "$entry" == ch-review ]]; then
            existing_ch="$(readlink -f "${existing_ch:?Use --existing-ch for review-only recovery}")"
            [[ -z "$existing_predictions$existing_export" ]] || { echo 'CH review does not use neo inputs' >&2; exit 2; }
        elif [[ -n "$existing_ch" ]]; then
            echo '--existing-ch is only for --entry ch-review' >&2; exit 2
        fi
        if [[ "$entry" == optional && -n "$existing_predictions$existing_export" ]]; then
            echo "Optional recovery uses its original selected configuration, without an existing export/prediction override" >&2; exit 2
        fi
        if [[ "$entry" == neo-prepare ]]; then
            [[ -z "$existing_export" ]] || { echo '--existing-export is for prediction/review' >&2; exit 2; }
        elif [[ -n "$existing_export" ]]; then
            # An afterok dependency may produce this export after submission.
            existing_export="$(readlink -m "$existing_export")"
        fi
        if [[ "$entry" == neo-review ]]; then
            existing_predictions="$(readlink -m "${existing_predictions:?Use --existing-predictions}")"
        else
            [[ -z "$existing_predictions" ]] || { echo '--existing-predictions is for neo-review' >&2; exit 2; }
        fi ;;
    *) echo "Unknown entry: $entry" >&2; exit 2 ;;
esac
unset WIGITS_DATA_MANAGEMENT_CONFIG

if [[ -n "$task_config" && ( "$entry" != native || "$resume" != true ) ]]; then
    echo '--task-config requires a native --resume' >&2;exit 2
fi
case "$controller" in slurm|login) ;; *) echo 'Controller must be slurm or login' >&2; exit 2 ;; esac
if [[ "$controller" == login ]]; then
    [[ "$entry" == native && -z "${dependency:-${SBATCH_DEPENDENCY:-}}" && -z "${SLURM_JOB_ID:-}" ]] || {
        echo 'Login controller requires a native entry outside Slurm, without a dependency' >&2; exit 2;
    }
fi
source "$config"
if $fir_recovery; then
    [[ "$entry" == native && "$resume" == true && -n "$recovery_workflow" && -z "$task_config" ]] || {
        echo '--fir-recovery requires native --resume --workflow-dir, without --task-config' >&2;exit 2;
    }
    [[ "${WIGITS_SITE_CONFIG:-}" == */fir.config ]] || { echo 'Fir recovery cannot run on another site' >&2;exit 2; }
    recovery_nodes="${WIGITS_SLURM_EXCLUDE_NODES:+$WIGITS_SLURM_EXCLUDE_NODES,}$recovery_nodes"
    recovery_nodes="$(python3 "$recovery_workflow/fir_alignment_recovery.py" policy --star-min-hours "$star_min_hours" --exclude-nodes "$recovery_nodes" | python3 -c 'import json,sys;print(json.load(sys.stdin)["exclude_nodes"])')"
    export WIGITS_FIR_RECOVERY_SITE=fir WIGITS_FIR_RECOVERY_STAR_MIN_HOURS="$star_min_hours"
    export WIGITS_FIR_RECOVERY_EXCLUDE_NODES="$recovery_nodes"
    export WIGITS_SLURM_EXCLUDE_NODES="$recovery_nodes"
    task_config="$recovery_workflow/conf/fir_alignment_recovery.config"
elif [[ "$star_min_hours" != 12 || "$recovery_nodes" != fc30622,fc30628 ]]; then
    echo 'Recovery resource options require --fir-recovery' >&2;exit 2
fi
# Site-local scheduler policy applies to native and optional controller jobs.
exclude_args=()
if [[ -n "${WIGITS_SLURM_EXCLUDE_NODES:-}" ]]; then
    exclude_args=(--exclude="$WIGITS_SLURM_EXCLUDE_NODES")
fi
entry_workflow="${WIGITS_WORKFLOW_DIR:-$recovery_workflow}"
unset WIGITS_RUNTIME_WORKFLOW WIGITS_RESUME_STORAGE_POLICY
if [[ "$entry" == native && -n "$recovery_workflow" ]]; then
    entry_workflow="$(readlink -f "$recovery_workflow")"
    [[ -f "$entry_workflow/run_full_native.sbatch" ]] || { echo 'Pinned native runtime entry is missing' >&2;exit 2; }
    export WIGITS_RUNTIME_WORKFLOW="$entry_workflow"
    MONITOR_SOURCE="$entry_workflow"
fi
if $monitor; then
    [[ -f "$MONITOR_SOURCE/seqera_monitoring.sh" ]] || MONITOR_SOURCE="$WIGITS_WORKFLOW_DIR"
    source "$MONITOR_SOURCE/seqera_monitoring.sh"
    wigits_seqera_credentials
    export WIGITS_MONITORING_CONFIG="$MONITOR_SOURCE/conf/seqera.config"
    if [[ "${WIGITS_SITE_CONFIG:-}" == */narval.config && "$controller" != login ]]; then
        echo 'Narval monitoring requires --controller login because compute nodes cannot reach Seqera' >&2; exit 2
    fi
fi
# CLI overrides the prepared site value; old packages use the measured default.
if [[ "$entry" == native ]]; then
    controller_time="${controller_time:-${WIGITS_CONTROLLER_TIME:-4-00:00:00}}"
elif [[ "$entry" == ch-review ]]; then
    controller_time="${controller_time:-04:00:00}"
else
    controller_time="${controller_time:-1-00:00:00}"
fi
# Apply submission dependencies to this head only, never nested sbatch calls.
dependency="${dependency:-${SBATCH_DEPENDENCY:-}}"
unset SBATCH_DEPENDENCY
dependency_args=()
# Globus source delivery may omit execute bits. Narval's site-selected Java shim
# must be executable before any task or offline startup is launched.
if [[ "${WIGITS_SITE_CONFIG:-}" == */narval.config ]]; then
    [[ -f "$WIGITS_WORKFLOW_DIR/esvee_java17.sh" ]] || { echo 'Narval Java17 shim missing' >&2;exit 2; }
    chmod u+x "$WIGITS_WORKFLOW_DIR/esvee_java17.sh"
fi
if [[ -n "$dependency" ]]; then
    dependency_args=(--dependency="$dependency")
fi
if [[ "$entry" != native ]]; then
    if [[ -f "$original_run/state/head_job.txt" ]]; then
        native_head="$(cat "$original_run/state/head_job.txt")"
        active_heads="$(squeue -h -u "$(id -un)" -o '%i')"
        if grep -Fxq "$native_head" <<< "$active_heads"; then
            echo "Original controller $native_head is still active; keep it running" >&2; exit 2
        fi
    fi
    recovery="$original_run/extensions/recovery/native-intake-v1.9.0/$entry"
    if [[ "$entry" == ch-review ]]; then
        recovery="$original_run/extensions/recovery/$(basename "$(dirname "$recovery_workflow")")/$entry"
    fi
    mkdir -p "$original_run/logs" "$recovery/state"
    if [[ -f "$recovery/state/head_job.txt" ]]; then
        $resume || { echo 'Already submitted; use --resume after the previous recovery head ends' >&2; exit 2; }
        previous="$(cat "$recovery/state/head_job.txt")"
        [[ -z "$(squeue -h -j "$previous" -o '%i')" ]] || { echo "Recovery head $previous is still active" >&2; exit 2; }
    fi
    optional_args=("$original_run" "$entry" "$existing_predictions" "$existing_export")
    [[ "$entry" != ch-review ]] || optional_args+=("$existing_ch")
    job="$(sbatch --parsable --account="$SLURM_ACCOUNT_CPU" --time="$controller_time" "${exclude_args[@]}" "${dependency_args[@]}" \
        --job-name="${original_run##*/}-$entry" --chdir="$original_run" \
        --output="$original_run/logs/$entry-%j.out" --error="$original_run/logs/$entry-%j.err" \
        --export="ALL,WIGITS_RECOVERY_WORKFLOW=$recovery_workflow" \
        "$recovery_workflow/run_optional_recovery.sbatch" "${optional_args[@]}")"
    printf '%s\n' "${job%%;*}" > "$recovery/state/head_job.txt"
    printf '%s\n' "$controller_time" > "$recovery/state/head_walltime.txt"
    printf '%s\n' "${dependency:-none}" > "$recovery/state/head_dependency.txt"
    printf '%s\n' "$entry" > "$recovery/state/entry.txt"
    echo "Submitted ${job%%;*}"
    echo "Entry: $entry"
    echo "Run: $recovery"
    exit 0
fi
run_dir="$RUN_ROOT/${WIGITS_RUN_ID:?Set WIGITS_RUN_ID in the supplied configuration}"
[[ -z "$original_run" || "$(readlink -f "$run_dir")" == "$original_run" ]] || { echo 'Frozen site.env points to a different original run' >&2;exit 2; }
package="$run_dir/package"
if $fir_recovery && [[ -f "$run_dir/state/retired_work_intermediates.json" ]]; then
    echo 'Work cache is retired; use its recorded final-product recovery, not a native resume' >&2;exit 2
fi
mkdir -p "$package" "$run_dir/logs" "$run_dir/state"
# This also prevents a second scheduler head while a login controller is active.
exec 9>"$run_dir/state/controller.lock"
flock -n 9 || { echo 'A launcher/login controller already holds this run' >&2; exit 2; }
if $fir_recovery; then
    python3 "$recovery_workflow/fir_alignment_recovery.py" policy \
        --star-min-hours "$star_min_hours" --exclude-nodes "$recovery_nodes" \
        > "$run_dir/state/fir_alignment_policy-$(date -u +%Y%m%dT%H%M%SZ)-$$.json"
fi
if [[ -n "$storage_policy" ]]; then
    [[ ! -f "$package/data_management.json" ]] || { echo 'Use the original managed execution for this package; legacy storage adoption is not required' >&2;exit 2; }
    recovery_state="$run_dir/state/recovery/$(basename "$(dirname "$entry_workflow")")"
    mkdir -p "$recovery_state"
    python3 - "$storage_policy" "$recovery_state" <<'STORAGE'
import json,sys
from pathlib import Path
source=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);policy=json.loads(source.read_text())
site=json.loads(Path(policy['site_config']).read_text())
policy['site_config']=str(out/'site_profile.json')
for name,data in [('data_management.json',policy),('site_profile.json',site)]:
    target=out/name
    if target.exists() and json.loads(target.read_text())!=data:raise SystemExit('Recovery binding differs: '+str(target))
    if not target.exists():target.write_text(json.dumps(data,indent=2)+'\n')
STORAGE
    export WIGITS_RESUME_STORAGE_POLICY="$recovery_state/data_management.json" WIGITS_STORAGE_CONTROLLER=login-nohup
fi

# Resume reuses the same manifest, release and selected options.
copy_once() {
    if [[ -e "$2" ]]; then cmp -s "$1" "$2" || { echo "Existing package differs: $2" >&2; exit 2; }
    else cp "$1" "$2"; fi
}
copy_once "$manifest" "$package/samplesheet.csv"
copy_once "$config" "$package/site.env"
for name in input_plan.json release.json case_manifest.json laboratory.json clinical_context.json native_runtime.config site_profile.json; do
    [[ ! -f "$(dirname "$manifest")/$name" ]] || copy_once "$(dirname "$manifest")/$name" "$package/$name"
done
if [[ -e "$package/workflow" || -L "$package/workflow" ]]; then
    [[ "$(readlink -f "$package/workflow")" == "$(readlink -f "$WIGITS_WORKFLOW_DIR")" ]] || {
        echo 'Existing package uses a different release' >&2; exit 2;
    }
else ln -s "$WIGITS_WORKFLOW_DIR" "$package/workflow"; fi
extensions="${WIGITS_EXTENSIONS_CONFIG:-}"
if $blood_ch; then
    extensions="${extensions:-${WIGITS_BLOOD_CH_CONFIG:?Prepared extension configuration required}}"
fi
if [[ -n "$extensions" ]]; then
    copy_once "$extensions" "$package/optional_extensions.json"
    python3 - "$package/optional_extensions.json" "$blood_ch" <<'PY'
import json, sys
d=json.load(open(sys.argv[1]))
if not d['cases'] or any((sys.argv[2]=='true' and c['options'].get('blood_ch') is not True) or
    (c['options'].get('blood_ch') and c['laboratory'].get('normal_specimen_type','').strip().casefold() != 'blood') for c in d['cases']):
    raise SystemExit('Blood CH requires a selected branch and a recorded blood normal')
PY
elif [[ -f "$package/optional_extensions.json" ]]; then
    echo 'This package already selects extensions; repeat its original options' >&2; exit 2
fi
if [[ -f "$run_dir/state/head_job.txt" ]]; then
    $resume || { echo 'Already submitted; use --resume only after the previous head ends' >&2; exit 2; }
    previous="$(cat "$run_dir/state/head_job.txt")"
    if [[ -n "$(squeue -h -j "$previous" -o '%i')" ]]; then
        echo "Previous head $previous is still active" >&2; exit 2
    fi
    mkdir -p "$run_dir/state/attempts/$previous"
    for saved in head_job.txt head_walltime.txt head_dependency.txt; do
        [[ ! -f "$run_dir/state/$saved" || -e "$run_dir/state/attempts/$previous/$saved" ]] || cp "$run_dir/state/$saved" "$run_dir/state/attempts/$previous/$saved"
    done
fi
if [[ -n "${WIGITS_DATA_MANAGEMENT_CONFIG:-}" ]]; then
    "${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}" \
      "$WIGITS_WORKFLOW_DIR/fir_data_management.py" preflight --config "$WIGITS_DATA_MANAGEMENT_CONFIG"
    copy_once "$WIGITS_DATA_MANAGEMENT_CONFIG" "$package/data_management.original.json"
    if [[ ! -f "$package/data_management.json" ]]; then
        python3 - "$package" <<'POLICY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]);d=json.loads((p/'data_management.original.json').read_text())
d['site_config']=str(p/'site_profile.json')
(p/'data_management.json').write_text(json.dumps(d,indent=2)+'\n')
POLICY
    fi
fi
native_args=()
if [[ -n "${WIGITS_NATIVE_EXTRA_CONFIG:-}" ]]; then
    native_args=(-c "$WIGITS_NATIVE_EXTRA_CONFIG")
fi
if $monitor; then
    native_args+=(-c "$WIGITS_MONITORING_CONFIG" -with-tower -name "mohcc_$(date -u +%Y%m%d_%H%M%S)_${RANDOM}")
fi
if [[ -n "$task_config" ]]; then
    [[ "$entry" == native && "$resume" == true ]] || { echo '--task-config requires a native --resume' >&2;exit 2; }
    task_config="$(readlink -f "$task_config")"
    [[ -f "$task_config" ]] || { echo 'Task config missing' >&2;exit 2; }
    [[ ! -f "$MONITOR_SOURCE/esvee_java17.sh" ]] || chmod u+x "$MONITOR_SOURCE/esvee_java17.sh"
    export WIGITS_RECOVERY_WORKFLOW="$MONITOR_SOURCE"
    native_args+=(-c "$task_config")
fi
start_storage() {
    [[ "${WIGITS_STORAGE_CONTROLLER:-}" == login-nohup ]] || return 0
    controller_policy="${WIGITS_RESUME_STORAGE_POLICY:-$package/data_management.json}"
    [[ -f "$controller_policy" ]] || return 0
    storage_args=()
    [[ -z "${1:-}" ]] || storage_args=(--analysis-job "$1")
    "${WIGITS_QC_PYTHON:-/home/ghaedi/miniforge3/bin/python}" \
      "$entry_workflow/fir_data_management.py" start --mode watch \
      --run-dir "$run_dir" --config "$controller_policy" "${storage_args[@]}"
}
if [[ "$controller" == login ]]; then
    # Foreground controller: keep this shell in tmux; scientific tasks use Slurm.
    printf '%s\n' "$(hostname):$$" > "$run_dir/state/controller_login.txt"
    export WIGITS_SITE_ENV="$package/site.env"
    log="$run_dir/logs/login-head-$(date -u +%Y%m%dT%H%M%SZ)-$$"
    cd "$run_dir"
    echo "Login controller: $(hostname):$$; tasks remain on Slurm"
    echo "Log: $log.out"
    start_storage
    status=0
    bash "$entry_workflow/run_full_native.sbatch" "$package" "$WIGITS_RUN_ID" "${native_args[@]}" > >(tee "$log.out") 2> >(tee "$log.err" >&2) || status=$?
    printf '%s\n' "$status" > "$run_dir/state/controller_login_exit.txt"
    exit "$status"
fi
job="$(sbatch --parsable --account="$SLURM_ACCOUNT_CPU" --time="$controller_time" "${exclude_args[@]}" "${dependency_args[@]}" \
    --job-name="$WIGITS_RUN_ID" --chdir="$run_dir" \
    --output="$run_dir/logs/head-%j.out" --error="$run_dir/logs/head-%j.err" \
    --export="ALL,WIGITS_SITE_ENV=$package/site.env,WIGITS_WORKFLOW_DIR=$WIGITS_WORKFLOW_DIR" \
    "$entry_workflow/run_full_native.sbatch" "$package" "$WIGITS_RUN_ID" "${native_args[@]}")"
printf '%s\n' "${job%%;*}" > "$run_dir/state/head_job.txt"
printf '%s\n' "$controller_time" > "$run_dir/state/head_walltime.txt"
printf '%s\n' "${dependency:-none}" > "$run_dir/state/head_dependency.txt"
if ! start_storage "${job%%;*}"; then
    echo "Analysis head ${job%%;*} is submitted, but login storage startup failed. Restart --watch on the login node; do not resubmit the analysis." >&2
    exit 3
fi
echo "Submitted ${job%%;*}"
echo "Controller walltime: $controller_time"
echo "Dependency: ${dependency:-none}"
echo "Run: $run_dir"
