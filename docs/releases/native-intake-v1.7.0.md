# Native intake v1.7.0 — scratch outputs and local RNA sorting

Owner direction November29: avoid intermittent Fir project EDQUOT during
compact retention and address Narval's RNA sort I/O stalls. This numbered
component consolidates native-intake/v1.6.2 and runtime-recovery/v0.5.1 on
`codex/scratch-output-rna-local`; main and older releases remain unchanged.

## Changes

- Fir policy `output_root` separates runtime products from persistent code and
  references. Set it to `/scratch/ghaedi/mohcc` and `deliverables_root` to its
  `deliverables` child. Retained compact results and DNA/RNA QC cache/report
  writes use scratch; original laboratory inputs and resources stay on project.
- Completed old project QC is read-only input. Retry migrates its small cache,
  rebinds stored paths and redelivers HTMLs without recalculating metrics.
  Run aggregation reads legacy/current caches once per analysis ID.
- RNA input-v6 sizes sort memory/time from the actual unsorted BAM and passes
  an explicit per-thread buffer using70% of allocated RAM.64 CPUs are retained.
  Other RNA and DNA sizing/scientific settings are unchanged.
- Fir/Narval execute the unchanged native sort module in `$SLURM_TMPDIR`, with
  input symlinks and `rsync` stage-out. This is necessary because upstream
  hard-codes its temporary prefix, and plain stage-out copy dereferences the
  wildcard-matched input link into another large BAM. `rsync` must be available
  on the compute node. Only completed declared products return to shared work.
- The explicit ESVEE Java17 recovery config now also imports the same input-v6
  sort settings/local I/O policy. The original run/package/cache are reused.

Narval's existing1,106,885,934,258-byte input resolves to64CPU/128GiB/12h,
1433MiB/thread and326GiB required node-local free space. This is an initial
allowance, not a measured full-size Narval completion guarantee. STAR's native
uncompressed output is retained. A failed sort restarts from that saved BAM;
finished DNA and STAR should remain cached. Do not start a second controller
while the current one is active. No active job is cancelled by installing this.

The compact scratch products remain protected from bulk work cleanup, but
scratch is not a durable archive. BAMs/indexes can be retired only after the
whole nearline task succeeds; nearline can be retired only after RC2 return
succeeds. NAS per-library acquisition paths, selected optional-reader gates,
original evidence and the KQ0113 archive exclusion remain unchanged.

## Validation

293 unit tests pass with3 existing skips,3 SAGE adapter tests pass,44 shell
checks and `git diff --check` pass. Tests include legacy QC path migration,
no project output writes, compact retention and failed/successful nearline
custody gates using synthetic transfer data.

Published test source `84c6989`:

| Slurm job | Result | Scope |
|---|---|---|
|12518938|COMPLETED0:0,13s|Real upstream samtools1.21 sort module/container, regional BAM, forced8 spill files, node-local cwd, preserved input link, all records unchanged, coordinate sort and unrelated DNA fixture CACHED on resume|
|12518939|COMPLETED0:0,5s|Actual Nextflow RNA task directives and per-thread buffers,100/1,633GiB sparse metadata fixtures; no sequence reads|
|12518935|COMPLETED0:0,1s|Synthetic scratch retention, legacy DNA/RNA QC reuse and nearline success/failure gates|

An initial canary12518928 exposed default stage-out input copying and a logging
assertion; fixed to symlink-preserving rsync. Second12518934 passed sort/record
checks but its test header pipeline exited141 from `head`/SIGPIPE; the corrected
header check passes12518938. No patient analysis was affected by these tests.
Private canary receipts are under
`/global/scratch/hpc6049/scratch_rna_recovery_20261129/`.
Worker deployment and full-size execution are separate evidence.

See [Fir operations](../FIR_DATA_MANAGEMENT.md),
[RNA sizing](../RNA_RESOURCE_SIZING.md) and
[explicit ESVEE recovery](../ESVEE_RUNTIME_RECOVERY.md).
