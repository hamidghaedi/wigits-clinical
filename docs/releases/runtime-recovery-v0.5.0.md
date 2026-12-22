# Runtime recovery v0.5.0

Explicit ESVEE Java17 runtime binding and task-input RNA-sort walltime overlay,
selected through the maintained native launcher's new `--task-config` option.
Uses the existing frozen native package and -resume. The original ESVEE2.0.1
JAR, native wrapper, data, reference, filters and memory/CPU remain unchanged;
its Java version is reported accurately. The existing v1.3.2 monitoring route
is retained. This separate recovery component does not replace the deployed
v1.6.0 RNA/data-management entry or change shared/default scientific profiles.

[Diagnosis, limits, commands and tests](../ESVEE_RUNTIME_RECOVERY.md):232 unit
tests pass(3 skips); real Slurm12517286/88/89 pass0:0. Full-size Narval ESVEE
recovery, final RNA sort and cache reuse remain pending owner execution.
