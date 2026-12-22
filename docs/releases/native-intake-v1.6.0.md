# Native intake v1.6.0 — additional RSeQC RNA diagnostics

Owner direction 28 November adds the standard RSeQC suite while retaining
MOHCCN minimum criteria and the native analytical workflow. The documented
nf-core/rnaseq seven-module set is used: bam_stat, inner_distance,
infer_experiment, junction_annotation, junction_saturation, read_distribution
and read_duplication. No Falco or extra flagstat task is introduced.

The existing pinned RSeQC5.0.3 container and Phase1 GRCh38 GENCODEv44 BED12
are worker resources, separate from lightweight release code. The BED is a
labelled QC annotation; native STAR/ISOFOX GENCODEv38 is unchanged. RNA input
BAMs are read through task symlinks, not copied. Each module has one CPU with
BAM-size memory/walltime allowances; these are initial full-size allowances,
not a validated full-size benchmark. Raw read-pair/Q30 measurements remain
separate from the tool's sampled diagnostics and no new pass threshold is added.
Read-distribution tags are not a whole-library coding fraction or rRNA estimate.

Small outputs, actual commands/versions, plots and junction BEDs are retained
for project storage and run-level MultiQC. The same case helper upgrades an
old minimum-only receipt using retained raw QC, including when FASTQs have
already been retired. A matching complete suite is reused. Configured required
modules must be retained before BAM retirement. Existing running native
packages are not changed. Old caches missing diagnostics are explicitly
incomplete for those diagnostics during aggregation; no BAM scan is launched
by the standalone run-level renderer.

The existing RNA Slurm entry also accepts `--existing RUN POLICY` for QC-only
execution. That entry never invokes storage, cleanup or native scientific
analysis. See [the generic contract/commands](../RNA_LABORATORY_QC.md).

Validation: 267 unit tests pass, 3 existing skips; all43 tracked shell sources
pass syntax checks. Real regional BAM-derived fixture suite12517094 completed
0:0 in2m38, all seven modules exit0, pinned version5.0.3, and MultiQC recognises
all seven result sets. This is a tool test, not whole-sample QC/performance.
Post-hoc retained report12517105 completed0:0 in1m08 with deliberately absent
BAM/FASTQ paths. It reproduces all18 RSeQC saved text tables and the raw summary
exactly; only saved-file copy/rendering ran. The first suite used pushed2cf96b6,
retained report used ed115cb. Subsequent existing-entry/source-discovery work
8eaa728 is covered by unit/shell tests and entry replay12517107 (0:0,2m09):
old minimum-only receipt upgraded with two selected diagnostics, reused raw QC
while FASTQ paths were deliberately absent, and retained the new receipt. No raw
producer, native analytical or storage task ran in that entry replay.
Worker file delivery and full-size patient execution are separate facts and
are recorded by the coordinator. No live patient or storage job was submitted.
