# Native intake v1.3.1 — Narval offline startup

Patch release on v1.3.0; no Fir data-management, path/layout migration, cleanup,
scientific rule, resource request or reference change. Narval paths explicitly
export NXF_OFFLINE=true before Nextflow/module startup. This disables remote
profile includes and latest-version checks on offline compute nodes. Existing
source plugins stay pinned to nf-schema2.7.2.

The reusable test_offline_startup.sbatch reads the configured local caches, checks
27 recorded native image names/sizes, inspects all available image headers and
starts the real pinned native source with --help in offline mode. No analysis
input is supplied and no analytical task is launched. It writes completion.json
only after success; target execution is separate from metadata presence.

For the failed frozen Narval v1.3.0 attempt, export NXF_OFFLINE=true in the owner
shell and use the existing launcher/package with --resume. This preserves source
checksums, options, FASTQs and logs. New v1.3.1 profiles carry offline mode directly.

Owner must execute the startup probe on Narval because coordinator SSH authentication
is rejected. After a successful compute probe, resume the existing attempt.
Layout and cleanup remain paused pending final owner paths.
