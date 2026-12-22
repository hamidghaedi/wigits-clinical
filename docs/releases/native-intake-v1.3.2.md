# Native intake v1.3.2 — optional Seqera monitoring

Adds `--monitor` and `--controller slurm|login` to the existing reusable native
launcher, preserving Slurm submission as the default. Narval uses a persistent
login controller for telemetry and the unchanged Slurm scientific executor.
The previous v1.3.1 offline startup correction remains included. Fir's separate
data-management development, layout changes and cleanup are excluded.

Credentials remain in a cluster-local owner-owned mode600 private file outside
the project. The plugin is pinned to nf-tower1.28.1, compatible with the selected
Nextflow26.04.4, and is loaded only when monitoring is requested. No secret is
placed in package/config/launch arguments. Anonymous generated run names use
the supported lowercase grammar. New optional-entry execution also supports
the same monitoring configuration; frozen old optional scripts are unchanged.

Regression coverage executes mocked submissions, an actual foreground head
invocation with preserved package/source and propagated failure, credential
permissions, Narval connectivity guards and dependency rejection. Real monitored
runtime validation and target transport are recorded separately after execution.
Read [monitoring commands](../SEQERA_MONITORING.md).

The first actual native startup test12517039 exposed Nextflow's replacement
semantics for a later plugins block: the monitoring block displaced the native
nf-schema pin and offline startup correctly failed. The adapter config now
explicitly retains both nf-schema2.7.2 and nf-tower1.28.1; no native source edit
or remote plugin download is used. The corrected native startup test12517040 passed0:0 in15s, with both pinned plugins, native schema help and no analysis inputs/tasks.

Validation:230 unit tests (three existing skips) pass. Real Nextflow26.04.4
monitored Hello canary12517034 completed0:0 in8s,4/4 tasks. Seqera API confirms
run3FU9tMGcLGbaw9 SUCCEEDED in the approved private workspace. This proves the
current runtime/plugin/private workspace on Frontenac, not Narval connectivity
or target credential availability. Narval remains an owner-operated validation.
