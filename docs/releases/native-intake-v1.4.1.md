# Native intake v1.4.1 — standalone Fir QC binding

Preserves [v1.4.0](native-intake-v1.4.0.md) data-management behaviour and binds
standalone run aggregation explicitly to the configured Fir project/scratch
roots and `conf/fir_paths.env`. It must not inherit a missing site environment
and fall back to Frontenac. A subprocess regression invokes the real Slurm script
with synthetic reporting helpers, without inherited WIGITS_SITE_ENV, and checks
the resulting site/root environment. No scheduler, scientific jobs or data are
modified. The previous tag remains immutable; no worker selected it.

244 unit tests (three existing skips),14 feature tests and three adapter tests
pass. Prior real rendering/native-intake/transport canaries are unchanged; the
remaining Fir execution step is the non-destructive compute preflight.
