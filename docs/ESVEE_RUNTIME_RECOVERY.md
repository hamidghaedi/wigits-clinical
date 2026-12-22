# ESVEE runtime recovery with completed-work reuse

Use the maintained `native-intake/v1.7.1` recovery launcher/config. Its RNA
sort and Java17 behavior are identical to v1.7.0
(`8455bd92344e2a8002325019d5afea54cfea759b`); v1.7.1 changes only the archive
Globus CLI deadline. An already-resumed v1.7.0 native run stays unchanged. It consolidates the earlier
runtime-recovery/v0.5.1 Java17 binding with scratch-output management and the
input-v6 node-local RNA sort policy. Both Fir and Narval receive the same release;
site paths differ. Existing frozen analyses require the explicit resume overlay
below: installing a new release or updating a future profile does not change a
running job or its saved package. The v0.5.1 tests below are historical evidence.

The observed Narval ESVEE2.0.1 image runs Conda OpenJDK22.0.1. Its first attempt
crashed in G1ConcurrentMark::mark_in_bitmap; the retry subsequently failed parsing
an in-memory integer value `3}` after depth calculation. The retained raw VCF
contains 65,061 records with clean VF values and no `3}`. Both default22 and
replacement17 parse those raw genotypes successfully in the small replay.
This does not establish the precise corruption mechanism or prove a full-size
recovery. Do not edit the VCF or coerce malformed values to integers.

The explicit ESVEE-only container binding uses the existing Alliance
Temurin17.0.21 runtime, mounted with its CVMFS loader dependencies. A three-line
Java executable shim preserves the native ESVEE wrapper, identical JAR, all
scientific arguments, JNI library and actual version reporting. Native task
`java --version` now reports17. Other processes retain their existing runtimes.
The pinned HMF source targets Java17:
https://github.com/hartwigmedical/hmftools/blob/esvee-v2.0.1/pom.xml .

The current overlay also imports `rna_sort_resources.config` and
`rna_sort_local.config`. It retains64 CPUs, sets input-sized RAM/walltime and
explicit samtools per-thread buffers, and executes the unchanged native sort in
`$SLURM_TMPDIR` with symlink inputs and rsync stage-out. The observed Narval
1,106,885,934,258-byte BAM resolves to128GiB/12h,1433MiB per thread and326GiB
required node-local free space. The old v0.5.1 ten-hour time-only override did
not contain this local-I/O fix and remains insufficient for the diagnosed
shared-filesystem temp-write stall. See [RNA resource policy](RNA_RESOURCE_SIZING.md).
No biological interpretation/threshold, alignment source or new assay is added.

## Owner resume

Use the existing analysis's frozen package and cached work, with the new
launcher and explicit `--task-config`; keep the login controller in tmux.
Set `$mohcc` to the worker project and `$run` to the original analysis directory.

```bash
runtime="$mohcc/releases/WiGiTS/native-intake-v1.7.1/workflow"
bash "$runtime/run_native_fir.sh" \
  --manifest "$run/package/samplesheet.csv" \
  --config "$run/package/site.env" \
  --resume --controller login --monitor \
  --task-config "$runtime/conf/esvee_java17_recovery.config"
```

No new analysis ID, samplesheet, clinical pairing, reference, native source or
package/work deletion is needed. The original launcher rebuilds the same input
resource declarations; the explicit overlay changes only the two selected tasks.
`--task-config` requires a native resume and is forwarded to Nextflow. Its path
is recorded in the existing launch log; original package/source bindings remain.
Cache reuse and full analytical completion must be verified after execution;
source publication and compatibility tests alone do not establish them.

## Current v1.7.0 tests

Slurm12518938 passes the unchanged upstream native sort on a regional BAM with
forced temporary chunks: node-local cwd, symlink preserved, all records retained,
coordinate-sorted output and unrelated DNA fixture CACHED on resume.
Slurm12518939 verifies actual resource closures and per-thread buffers.
These are interface/I/O-path checks, not measured full-size Narval completion.
See [v1.7.0 release](releases/native-intake-v1.7.0.md).

## Earlier v0.5.1 tests (historical)

-233 unit tests pass,3 existing skips, including unchanged frozen-package bytes,
 task-config forwarding and rejection outside native resume.
-Slurm12517286 passes0:0 in13s: unchanged ESVEE JAR/version, Java17.0.21,
 all65,061 raw variants/130,122 genotypes, integer roundtrip and native BWA
 index loading/alignment. It validates runtime interfaces, not full analysis.
-Slurm12517288 passes0:0 in6s: real Nextflow directive evaluation on sparse
 synthetic metadata. RNA sort gets64CPU/80GiB/8h for100GiB and15h for1,633GiB;
 other RNA allocations retain the previous policy. No sequence reads occur.
-Slurm12517289 passes0:0 in7s: actual WGTS:ESVEE_CALLING:ESVEE process name,
 real containerOptions binding, original ESVEE wrapper, ESVEE2.0.1 and Java17.
-Initial probe12517285 failed because the CVMFS runtime's ELF loader was not
 bound; corrected12517286 passes. Initial config canary12517287 rejected
 top-level config declarations; moving them into the task directive closure
 passes12517288. These failed development probes changed no patient data.

Private test/transport receipts and bounded original logs are recorded by the
coordinator. The user operates Narval; no remote patient job is submitted by
this component's publication. Existing work and cleanup/layout holds remain.

Worker-transfer correction v0.5.1: actual Globus listing on Narval showed the
shim delivered as0640. The maintained launcher restores its owner execute bit
before selecting the task config; file contents are unchanged. The integration
test starts from0640 and verifies successful resume/unchanged bytes. No manual
chmod or edit inside the container is required.
