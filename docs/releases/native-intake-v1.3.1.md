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

Validation:224 unit tests (three existing skips) pass. Frontenac compute probe
12517028 completed0:0 in27s with unusable HTTP/HTTPS proxy settings: pinned
nf-schema2.7.2 loaded offline, all27 native image sizes matched and91 cached
image headers were inspected. Native --help completed without analysis inputs
or task submission. Independent Narval metadata lists35 cached images, with
all27 native names/sizes matching and plugin classes/JARs present. Narval compute
execution is still owner-run because coordinator SSH authentication is rejected.
