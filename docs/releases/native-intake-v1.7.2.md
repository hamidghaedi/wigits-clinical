# Native intake v1.7.2 — recover RC2 returns safely

Owner diagnosis: Fir return heads7331416/7334386/7337000 reached their24h wall
limits while RC2 STOR writes failed with PERMISSION_DENIED. Successful6-file
nearline copies remained; no returned.json was written. This release addresses
storage recovery only and does not fix external RC2 permissions automatically.

- Stop on active PERMISSION_DENIED, retain task/error-event receipts, cancel only
  that transfer and print the error immediately. Transient faults may recover.
- Explicit --retry-failed archives a terminal failed RC2 request/status and uses
  a fresh submission ID. Active/inactive/successful tasks remain reused.
- --return-only on the existing reusable Slurm entry skips science, QC,
  retained-output copies, nearline restaging and scratch cleanup.
- Explicit23h transfer deadline/bounded wait leaves time under the24h default
  Slurm limit. Per-command timeout remains300s. Custom limits need a margin.
- Keep all nearline BAMs/indexes until the complete RC2 task succeeds. Preserve
  original run/sample NAS destinations, ownership, native source and completed work.

## Validation

310 unit tests pass (3 existing skips), including13 new recovery regressions.
Tests exercise an actual synthetic Globus CLI subprocess protocol, FAILED task
history/new submission IDs, uncertain POST reuse, active-task deduplication,
permission cancellation, transient recovery, wait budget, shell entry routing,
nearline retention on failure and exact6-file success cleanup. All fixture files
are synthetic. Source whitespace and shell syntax checks pass. Slurm12524533 COMPLETED0:0 in1s from published clean
`32f825d5fe94375b245d85f401152b936597ec96`: all10 return-client/shell/subprocess
regressions pass in0.519s on the compute node. All41 current workflow/tool shell
entries pass syntax checks. No patient transfer/restart or RC2 permission change
has been performed.

Operating instructions: [Fir data management](../FIR_DATA_MANAGEMENT.md).
