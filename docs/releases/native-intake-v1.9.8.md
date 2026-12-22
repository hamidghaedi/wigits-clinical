# Native intake v1.9.8 — RC2 destination preflight

Only the legacy Fir direct-return controller changes. Native analysis, optional
branches, QC, resource policies, containers, results and work/cache behavior are
unchanged. Existing frozen runs and active controllers are never repointed.

Before a new/retried RC2 BAM task, validate every destination directory and
existing replacement file against the endpoint return identity hghaedi and
shared group hghaedi. Then copy zero-byte probes through the actual endpoints,
verify their zero size and remove only those exact probe names. Failed probes
retain their metadata and cannot submit a BAM task. Probe waits default600s
(configurable rc2_write_probe_timeout_seconds, capped3600s); existing ACTIVE,
INACTIVE and SUCCEEDED payload tasks are reused without a new probe.

Return-only uses saved plans and successful nearline receipts, preserving
completed science/QC, retained output and nearline copies until success. Start
via the existing run_data_management.sbatch --return-only entry on login, never
via Slurm. The new policy is paired with artifact-lifecycle/v2.1.0 on RC2: one
administrator normalizes existing artifact-tree metadata; every subsequent
shared return automatically prepares only its declared destinations.

Validation covers denied directory/file metadata, actual zero-byte probe
failure, changed nonempty probes not deleted, root/owner access semantics,
real nohup fixture handoff, task reuse and return-only custody. No analysis or
genomic payload is executed for this release validation.
