#!/usr/bin/env bash
# Called by the Narval sort beforeScript, on its allocated compute node.
set -euo pipefail
if [[ "${1:-}" == --whole-task ]]; then
    required_kib=${2:?combined spill and output free KiB required}
    [[ "$required_kib" =~ ^[1-9][0-9]*$ ]] || exit 2
    local_root=$(readlink -f "${SLURM_TMPDIR:?RNA sort requires SLURM_TMPDIR}")
    # Nextflow creates NXF_SCRATCH before beforeScript, then changes cwd later.
    here=$(readlink -f "${3:?Nextflow allocated scratch directory required}")
    [[ -d "$local_root" && -w "$local_root" && "$here" == "$local_root"/* ]] || {
        echo 'RNA sort must execute below allocated node-local storage; no shared-work fallback' >&2; exit 2;
    }
    available_kib=$(df -Pk "$local_root" | awk 'NR==2 {print $4}')
    [[ "$available_kib" =~ ^[0-9]+$ ]] && ((available_kib >= required_kib)) || {
        echo "Insufficient combined local storage: required_kib=$required_kib available_kib=$available_kib; no shared-work fallback" >&2; exit 2;
    }
    printf 'RNA_SORT_STORAGE=whole_task_local final_output=node_local required_kib=%s available_kib=%s cwd=%s\n' "$required_kib" "$available_kib" "$here"
    # Diagnostics measure the job-local tree, never the shared input symlinks.
    # Peak usage is sampled; it is not a continuous or universally safe bound.
    (
      while kill -0 "$PPID" 2>/dev/null; do
        printf '%s\t' "$(date -u +%FT%TZ)"
        du -sk -- "$here" | cut -f1
        sleep 60
      done
    ) > .rna-sort-local-usage.tsv 2>/dev/null &
    exit 0
fi
prefix=${1:?native sort prefix required}
required_kib=${2:?required local free KiB required}
[[ "$prefix" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ && "$required_kib" =~ ^[1-9][0-9]*$ ]] || {
    echo 'Invalid RNA sort storage arguments' >&2; exit 2;
}
local_root=$(readlink -f "${SLURM_TMPDIR:?RNA sort requires SLURM_TMPDIR}")
[[ -d "$local_root" && -w "$local_root" && "$local_root" != "$(pwd -P)" ]] || {
    echo 'RNA sort needs a writable, separate node-local directory' >&2; exit 2;
}
available_kib=$(df -Pk "$local_root" | awk 'NR==2 {print $4}')
[[ "$available_kib" =~ ^[0-9]+$ ]] || { echo 'Cannot determine local free space' >&2; exit 2; }
if ((available_kib < required_kib)); then
    echo "RNA sort local storage insufficient: required_kib=$required_kib available_kib=$available_kib; no shared-work fallback" >&2
    exit 2
fi
# Never replace a pre-existing file, directory or unrelated symlink.
# Our own dangling link may remain after a failed attempt's Slurm cleanup.
record=.rna-sort-local-storage.tsv
if [[ -e "$prefix" || -L "$prefix" ]]; then
    [[ -L "$prefix" && -f "$record" ]] || { echo 'RNA temporary prefix already exists' >&2; exit 2; }
    IFS=$'\t' read -r recorded_prefix recorded_target < "$record"
    [[ "$recorded_prefix" == "$prefix" && "$(readlink "$prefix")" == "$recorded_target" && ! -e "$prefix" ]] || {
        echo 'RNA temporary prefix is occupied; keep the previous attempt intact' >&2; exit 2;
    }
    rm -- "$prefix"
fi
temporary=$(mktemp -d "$local_root/wigits-rna-sort.XXXXXXXX")
ln -s -- "$temporary" "$prefix"
printf '%s\t%s\n' "$prefix" "$temporary" > "$record"
printf 'RNA_SORT_STORAGE=node_local_spill final_output=shared_workdir required_kib=%s available_kib=%s temp=%s\n' \
    "$required_kib" "$available_kib" "$temporary"
# Slurm owns local-directory retirement; do not replace Nextflow's traps.
