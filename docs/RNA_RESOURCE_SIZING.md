**Narval update December10:** native-intake/v1.10.2 replaces whole-task local/
shared-fallback sorting with node-local temporary chunks and shared final output.
CPU/RAM/time remain as documented below. Its explicit Slurm disk request and
runtime free-space guard supersede the historical Narval local-disk paragraphs;
see [the release note](releases/native-intake-v1.10.2.md). Fir remains unchanged.

# Task-input sizing for native RNA

Policy **input-v6**, November29,2026, updates only RNA sort on the input-v5
policy consolidated into v0.2.0. New execution
packages pin the selected published release or exact commit. DNA input-v4 resource
rules and analytical arguments are unchanged. Existing packages retain their
original bindings. See [release notes](releases/v0.2.0.md).

## Evidence and failure

Five completed full-size native RNA cases and one failed case supply26 task
attempts:22 successful and four failed duplicate-marking attempts.
The measurements below are per completed task, excluding queue time. Inputs
are literal stage-file sizes from existing metadata/cleanup receipts, not new
read scans. MaxRSS is the Slurm batch-step observation, not a guaranteed
simultaneous whole-job maximum. All full cases used64 CPUs for STAR, sort and
ISOFOX, and8 CPUs for Picard.

| Completed step | Jobs | Actual input range | Elapsed range | Peak RSS range |
|---|---:|---|---|---|
| STAR | 6 |55.55–78.57 GiB, all compressed RNA FASTQs |1.14–3.26h |64.85–96.25 GiB |
| samtools sort | 6 |1102.44–2373.29 GiB, unsorted BAM (five known sizes) |0.89–3.19h |53.05–54.01 GiB |
| MarkDuplicates | 5 |111.02–239.16 GiB, sorted BAM (four known sizes) |3.17–8.17h |80.29–93.73 GiB |
| ISOFOX | 5 |138.67–298.47 GiB, marked BAM (four known sizes) |0.32–0.67h |59.27–123.28 GiB |

KQ0017 MarkDuplicates twice ended at11h59m with exit140, using about93.5GiB
of112GiB allocated. The retained command lacks `--READ_NAME_REGEX null`; its
second log remains in optical comparisons. The package predates the validated
[RNA optical-comparison correction](RNA_DUPLICATE_MARKING.md). An earlier
attempt reached output writing before its limit, so do not describe all elapsed
time as optical work. These observations support insufficient walltime and the
missing RNA option; they do not indicate memory exhaustion.

Compressed FASTQ size alone is a poor proxy for downstream RNA: STAR emits
uncompressed, multimapping-containing BAMs. Use the actual input of each task.

## Initial request rules

Let G denote that task's actual input GiB (1024 cubed bytes). Time is rounded
up to whole hours, except duplicate marking uses two-hour increments. Memory
is rounded up to16GiB. The2x multiplier and startup allowance are explicit safety
margins, not a fitted prediction or universal validation.

| Step | Input | CPUs | Memory GiB before rounding | Walltime h before rounding |
|---|---|---:|---|---|
| STAR | Sum of all forward/reverse FASTQs passed to this task |64 |max(96,96+0.5G) |max(2,2×0.042G+0.5) |
| samtools sort | Unsorted BAM |64 |max(80,48+0.0625G) |max(8,2×0.004G+2), rounded up to 2h |
| MarkDuplicates | Sum of input sorted BAMs |8 |max(128,96+0.125G) |max(12,2×0.060G+1) |
| ISOFOX | Duplicate-marked BAM |64 |max(160,96+0.25G) |max(2,2×0.003G+0.5) |

Time rates round above the largest observed elapsed/input ratios with known
sizes: STAR0.0415, sort0.00154, MarkDuplicates0.0591, ISOFOX0.00296h/GiB.
The corrected duplicate-marking group has only one completed full case; older
successful optical-enabled tasks therefore remain a conservative reference,
not proof of corrected-mode scaling. Unknown-size observations inform memory
headroom and runtime floors but are not used to estimate a size rate.

RNA sort now explicitly passes `-m floor(0.70 × allocated_MiB / CPUs)M`,
using 70% of its allocation for per-thread buffers and reserving 30% for merge,
compression and other overhead. It keeps64 CPUs. On Fir/Narval the whole native
sort task runs in `scratch = '$SLURM_TMPDIR'`, with the input BAM symlinked and
only declared outputs staged back to the shared work directory. The upstream
module hard-codes `-T <prefix>` after extra arguments: setting `TMPDIR` or adding
another `-T` does not redirect those files reliably. No native module is changed.

Before sorting, require free node-local space of `ceil(0.30G+16)` GiB. This
allows about three times the observed compressed output/input ratio plus16GiB;
it is an initial planning allowance, not a guarantee for every RNA dataset.
Narval's measured1,106,885,934,258-byte unsorted BAM resolves to64 CPUs,
128GiB/12h,1433MiB per thread and326GiB local free space. This changes the I/O
path rather than treating10h of stalled writes as CPU demand. The native
uncompressed STAR output, aligner arguments and scientific values are unchanged.

The original4h limit came from frozen input-v5. The later10h limit came from
runtime-recovery/v0.5.1's explicit override. The new recovery config imports the
same input-v6 sort directives used for future packages, followed by the local
scratch policy. Existing frozen packages remain untouched. Only failed sort and
its dependent RNA tasks need rerunning; completed DNA and STAR stay cached when
the original Nextflow work/cache are retained. Partial sort chunks cannot be
resumed by samtools itself.
Picard retains8 CPUs; allocating64 does not turn it into a64-thread traversal.
The MarkDuplicates128GiB floor exceeds observed RSS by about37%. ISOFOX keeps
a160GiB floor because one completed full case used123GiB despite its small
runtime. Requests above768GiB/336h stop rather than silently clamping.

Outside the measured input ranges these rules are conservative extrapolations;
use the existing resource reports to review each completed execution. Duplicate
complexity, storage contention and hardware remain unmodelled variables.

## Wiring and recovery

`build_input_resources.py` emits the RNA task closures with the real native
process input names. `resources.json` records these as dynamic rules, without
pretending intermediate BAM sizes are known at launch. WGS-only packages omit
the RNA selectors. The full-native entry already loads the shared optical
comparison policy; use the current source rather than the older frozen queue
checkout for future packages.

For an existing failed run, preserve the original source, FASTQs, command,
session, DNA requests and work/cache. Add the RNA-only recovery overlay:

```bash
python3 workflow/prepare_run_recovery.py \
  --run /path/to/run --out /path/to/run/package_rna_resources \
  --route rna --rna-resources --session ORIGINAL_SESSION_UUID \
  --native-source /path/to/original/native/source
```

For the failed case's166.44GiB sorted BAM, MarkDuplicates resolves to
**8 CPUs,128GiB,22h**. Completed alignment/sort tasks must remain CACHED on
resume. Walltime directives alone do not change an analytical command; memory
affects the native Picard heap as before.

## Validation status

Python tests check workload scope, conservative retrospective envelope coverage,
fixed threaded CPU choices, Picard8 CPUs, limits and original-command recovery.
`tests/run_rna_resource_canary.sbatch` resolves all four actual variable shapes
through real Nextflow under Slurm, using sparse synthetic files and echo-only
tasks. It reads no sequence payload and runs no analytical tool. A passed canary
establishes directive resolution, not full-case speed or scientific equivalence.
Full-case recovery and actual allocations are recorded by the coordinator.

Private measured source table and Slurm snapshots:
`/global/scratch/hpc6049/rna_resource_sizing_20261123/measurements.csv`.
This directory retains the audit label from the preceding session; source
and recovery observations include November24 UTC.

## Narval RNA-sort walltime (native-intake/v1.10.3)

The generic input-v6 CPU/RAM/sort-buffer rules remain unchanged. Narval adds a
last-loaded, time-only overlay for fresh runs and explicit runtime recovery.
Initial hours = round up to2hours of max(24,0.012×unsorted-BAM-GiB+4).
The existing single retry receives1.5× that base, rounded up to2hours; requests
above72hours fail for review. No extra retry or changed error classification is
introduced. The node-local spill guard still caps input storage independently.

Evidence: KQ0031 has808.10GiB of STAR BAM and two approximately9h59m executions
under10h/64CPU/112GiB, reaching merge with node-local spill active. This failure
pattern is consistent with walltime exhaustion; direct Slurm accounting remains
an owner-side confirmation. KQ0010's1964.64GiB local-spill sort completed after a
longer allocation. This is a conservative I/O allowance, not a fitted timing
model. Requests are24/36h for the former and28/42h for the latter (initial/retry).
New policy changes no DNA, STAR, ESVEE, CPU, memory, sort arguments or storage.
See conf/narval_rna_sort_walltime.config and the published canary results.
