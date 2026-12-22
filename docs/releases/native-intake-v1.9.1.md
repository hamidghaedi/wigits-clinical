# Native intake v1.9.1 — Frontenac scheduling safeguard

New Frontenac packages exclude frnt130 after repeated low-CPU REDUX runs and
observed GPFS kernel waits on that node. Native analytical source, references,
resources, selected options and scientific commands retain v1.9.0 behavior.

`workflow/conf/frontenac_paths.env` supplies `WIGITS_SLURM_EXCLUDE_NODES`,
retaining additional caller exclusions and adding frnt130 once. The maintained
launcher passes the list explicitly to native and optional controller sbatch
calls. `workflow/conf/frontenac.config` also emits the exclusion for analytical
children and direct Nextflow invocations. Slurm's documented --exclude option
is used; no unsupported SBATCH_EXCLUDE environment assumption is made.

The policy belongs to Frontenac. Fir/Narval configuration files are unchanged;
without a site-supplied exclusion, their launcher arguments are unchanged.
Existing frozen packages and running jobs are not rewritten. For an older
run, use the existing explicit cache-preserving recovery and task-config route;
installing this release does not move its current allocation.

Retain the exclusion until CAC confirms that frnt130 is suitable again. This
avoids that node; it does not repair the GPFS driver/client. No administrator
filesystem change or patient job is performed by this release.

Verification: focused launcher/site/manifest/resume tests; resolved Nextflow
clusterOptions and synthetic native/optional sbatch captures. No real analytical
or scheduler job is submitted by those checks.

References: https://slurm.schedmd.com/sbatch.html#OPT_exclude . Operational
observations and test evidence are in the coordinator's maintained runtime-
recovery record and data/storage_records/kq0085_runtime_check_20261203/.
