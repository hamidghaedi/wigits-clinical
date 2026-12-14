# native-intake/v1.11.1 — Fir prospective walltime sizing

New Fir packages use the existing resource builder with input-adjusted,
conservative sample/caller walltime envelopes and a1.5× allowance on the
existing single retry. See [policy and measured basis](../FIR_WALLTIME_SIZING.md).
CPU, RAM, QC memory floor/retry, lane alignment, RNA policies, scientific
commands, source/reference bindings and controller time remain unchanged.
Narval/Frontenac do not select the Fir policy. Completed work, frozen packages
and current jobs are untouched.

Combines the published v1.10.4 Narval fully local RNA sort/safe intermediate
cleanup and v1.11.0 optional basic BAM-read recovery without changing either.
This component release does not move main or select a new upstream/reference.

Fir return reconciliation is operational metadata: successful replacement tasks
and NAS path/size checks supersede stale failed delivery status for KQ0122–24.
Historical failed records remain; no synthetic DELIVERED event, return retry,
cleanup or new analysis is triggered by the reconciliation sidecars.

Validation results are recorded in `tests/results/fir-future-walltime/` after
the published-source Slurm canary. Only new packages explicitly selecting this
release receive its Fir policy; publication is not permission to alter a live run.
