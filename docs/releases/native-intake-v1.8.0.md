# Native intake v1.8.0 — login-node nohup Globus controller

Owner contract, December1: Globus coordination belongs on worker login nodes,
without tmux, a compute allocation or compute-node internet. Analysis and heavy
QC remain Slurm. This component implements that contract for the existing Fir
storage policy; other workers receive identical source, without enabling a new
storage policy or rewriting their completed/frozen runs.

## Wiring

- The maintained native preparer marks new managed packages with
  WIGITS_STORAGE_CONTROLLER=login-nohup. The existing launcher starts one login
  watcher after the native head is submitted (including dependency-held heads).
- Managed compute writes stage_request.json and waits for stage_released.json.
  No storage sbatch, compute SSH or compute Globus call is used. Native case
  admission still waits for warm scratch release; RC2 return continues independently.
- The same reusable run_data_management.sbatch --stage/--return-only/--watch
  entries start nohup automatically when called with bash on login. Their name
  is retained for compatibility; Globus actions explicitly reject SLURM_JOB_ID.
- stdin is closed, streams redirected into the original run logs, state records
  host/PID/phase/error and a shared per-run lock prevents duplicate controllers.
  nohup survives logout/SIGHUP; after node reboot/termination repeat the entry to
  resume saved tasks. No service, cron, new credentials or cross-node SSH is added.
- Historical QC/bootstrap can stay Slurm with a login watcher started first.
  They finish through the same file handoff, without compute preflight/API calls.
- v1.7.2 permission-aware cancellation, explicit terminal-task retry and whole-task
  custody gates remain. No patient data, native source, reference, scientific
  settings or existing run package is changed by installation.

## Validation

324 unit tests pass (3 existing skips), including14 login-controller tests.
Tests use real nohup/subprocesses and a synthetic local Globus protocol fixture:
SIGHUP/session detachment, startup acknowledgement, duplicate lock, successful
stage/return, six-file preservation on permission failure, failed-task restart,
compute rejection/file handoff, native-launcher startup, historical bootstrap and
failed-analysis handling. Temporary accounting timeouts do not invent failures.
All41 current workflow/tool shell entries pass syntax checks; whitespace passes.
Slurm12524561 COMPLETED0:0 in16s from pushed clean
`64be889e854e3833b24e89d830b41049ba36b72c`: all14 login-controller tests pass
on the compute node with synthetic transport and simulated login environment.
This validates subprocess/handoff behavior, not real worker login networking.
No patient return has been started by this development work.

Operations: [Fir data management](../FIR_DATA_MANAGEMENT.md).
