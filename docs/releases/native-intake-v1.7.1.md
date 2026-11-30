# Native intake v1.7.1 — tolerate slow authenticated Globus startup

Owner diagnosis30November: Fir's valid Globus CLI took94seconds to answer
`whoami` on the login node. Archive7246425 stopped at the hard-coded60-second
identity preflight before QC/copy/staging; its afterok dependents did not run.
No re-login or credential repair is needed. This is separate from the older
project-retention EDQUOT failures and from Narval's old RNA sort allocation.

## Minimal change

The existing `fir_data_management.py` Globus wrapper uses one per-command
`globus_timeout_seconds` policy field, default300seconds. Preflight identity,
root access and transfer/status commands use that same deadline. A timeout
explains the policy field rather than displaying a raw Python traceback.
Genuine CLI/authentication failures still stop immediately; no automatic retry,
re-login, token copy or extra validation is introduced. The READY receipt
records the effective deadline. The transfer itself has no300-second overall
limit; its existing completion polling/custody logic remains unchanged.

This patch preserves v1.7.0's native scientific code, RNA local sort and input
resources, completed QC/recovery reuse, scratch output roots and whole-task
nearline/RC2 success gates. Existing packages/releases/running jobs are not
modified. Install the same numbered source on Fir/Narval with their own site
paths. Do not restart a working v1.7.0 Narval native resume for this archive-only
change. Retry eligible Fir archives through the existing reusable entry, keeping
KQ0113 excluded and the first two completed v1.2.0 recovery bindings.

## Validation

297 unit tests run successfully with3 existing skips. New regressions reproduce
the old60-second failure against the observed94-second startup requirement,
pass the default/custom deadline across identity and API calls, and preserve
actual authentication failure behavior. Existing source/custody/QC tests pass.
A Slurm canary exercises real subprocess deadlines using a tiny delayed fake
CLI, with no network/credentials or patient files; its result is recorded after
execution. This does not prove the current worker filesystem/network is fast.
