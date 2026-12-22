# native-intake/v1.10.2 — Narval local RNA-sort spill

Narval RNA sorts used a shared-work fallback for inputs above2TiB. For a
3,384,110,726,001-byte STAR BAM, the recovered sort read346.5GB and wrote24.2GB
in11h54m while using only36CPU-minutes. This is consistent with the previously
diagnosed shared temporary-file I/O bottleneck. Increasing walltime alone does
not fix that storage path. The preceding attempt is recorded as FAILED, not
TIMEOUT; exit140 alone does not establish its scheduler cause.

The new Narval-only policy leaves the final BAM in the native shared work
directory but places temporary chunks in a private directory below the allocated
`SLURM_TMPDIR`. The unchanged native module passes `-T <prefix>`; the beforeScript
creates that prefix as a directory symlink. SAMtools1.21 explicitly supports an
existing directory as its temporary prefix. No wrapper intercepts SAMtools,
no module/source/caller changes, re-alignment or read filtering are introduced.
CPU, memory, sort buffers, compression and time remain input-v6/frozen values.
Fir and Frontenac storage policies remain unchanged.

The local-spill allowance is `ceil(0.20 × input_GiB + 32)`GiB, with a reviewed
720GiB ceiling. The current observed compressed temporary/input-read ratio is
about0.07; the0.20allowance plus32GiB reserve is conservative engineering
headroom, not a universal compression bound or a guaranteed runtime model.
The existing0.30input allowance covered both local output and spill; this
route keeps only spill local. KQ0003 requires663GiB (`--tmp=678912M`), below
Narval's reported820000/880000MiB CPU-node local-disk capacities. The scheduler
request is explicit; no GPU is requested. A runtime free-space check still
protects against node co-tenants and rejects insufficient space before sorting.
Inputs above the reviewed envelope stop before submission; they never spill
silently back to shared scratch. Further storage review is then required.

An explicit `--resume --workflow-dir` on Narval now applies the selected
runtime recovery config after the original frozen final config. Otherwise the
old package could silently override the fix. Original native source, references,
manifest, cache/work roots and completed task results remain pinned. The new
config changes only RNA sort storage and existing serial LINX recovery rules.
A successful already-cached sort is not deliberately invalidated.

## Validation and use

Seven shell-behaviour tests cover insufficient/missing local storage, protection
of existing paths, and safe reuse of only our own dangling link. Launcher tests
check final-config precedence on Narval and unchanged Fir commands. The reusable
`tests/run_narval_local_spill_canary.sbatch` copies the exact native SAMtools
module, forces real spills, requests local disk through Slurm, preserves all
100,000 synthetic records, and checks unrelated cached tasks and shared final
output. Published-source Slurm12548278 passed the actual native-sort local-spill
behaviour test with100,000records unchanged and unrelated tasks cached. The
381-test offline suite passes with3skips. Narval Slurm disk admission remains
a required target canary, as recorded in
[the test results](../../tests/results/narval-local-spill/README.md); do not equate a delivered release with
an active corrected full-case run.

Run the published canary on Narval before switching an existing active sort.
Only after it passes, stop the old incomplete controller/task, then use the
existing `run_native_fir.sh --resume --run-dir ORIGINAL --workflow-dir NEW`
entry. No FASTQ restoration, alignment, ESVEE or other completed analysis should
be resubmitted. Verify actual cache reuse in the resumed production trace.
Never remove the completed STAR BAM or completed DNA work to recover this step.

Sources: [SAMtools1.21 temporary-prefix behaviour](https://www.htslib.org/doc/1.21/samtools-sort.html),
[Slurm temporary-disk request](https://slurm.schedmd.com/sbatch.html#OPT_tmp),
and the deployed [Nextflow26.04.4 Slurm executor](https://github.com/nextflow-io/nextflow/blob/v26.04.4/modules/nextflow/src/main/groovy/nextflow/executor/SlurmExecutor.groovy).
