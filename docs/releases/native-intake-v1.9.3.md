# Native intake v1.9.3: Narval fresh-run runtime binding

Fresh native runs on Narval now select the same Java17.0.21 wrapper used by the
successful KQ0061 recovery. The native ESVEE2.0.1 JAR, scientific arguments,
callers, references, CPU and RAM stay unchanged. Fir1.9.2 operational controls
remain explicitly selected; Narval does not inherit Fir node exclusions.

The Narval site includes the existing Java17/RNA-local-sort config. Runtime
lookup falls back to the pinned WIGITS_WORKFLOW_DIR for fresh launches; explicit
recovery bindings retain precedence. The reusable launcher repairs only the
shim execute bit if source transport omitted it. Existing frozen runs/releases
are not edited. Offline mode, cached nf-schema2.7.2 and task-local sort remain.

The existing offline compute probe now verifies the exact JDK/shim/container
binding by asking native ESVEE for its version before native offline help. A
missing JDK or wrong native version fails the probe before any analysis input.
`test_offline_startup.sbatch SITE_JSON OUTPUT_DIRECTORY` remains the reusable
worker command. The batch launcher accepts this probe's job ID as both chain
seeds, admitting at most two case controllers only after it succeeds.

Tests include full workflow unit regression, fresh Narval shim-permission
coverage, missing-JDK failure, offline JVM preflight and a published-source Slurm
container canary using the native ESVEE selector and Narval config. Target Narval
compute startup is a separate gate; coordinator SSH authentication failure does
not imply a worker job or software failure. No credentials are transferred.
