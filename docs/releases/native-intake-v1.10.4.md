# native-intake/v1.10.4 — Narval fully local RNA sorting

Narval alone executes the unchanged native SAMtools module on node-local disk,
including its final BAM. Inputs remain symlinks; rsync stages outputs back and
preserves input symlinks. The scheduler and runtime guard request
ceil(0.22 * unsorted_BAM_GiB + 32) GiB, capped at 760 GiB, with no shared fallback.
KQ0003 requests 726 GiB; this is engineering headroom inferred from the audit,
not a measured maximum for that sample. CPU, memory, buffers, scientific commands,
images, retry count and the v1.10.3 conservative walltime remain unchanged.
Sampled local-tree usage and final usage are logged; sampling can miss peaks.

The existing cleanup_completed_run.py gains --alignment-intermediates-only.
Preview is read-only. Apply requires native completion, successful selected
optional work, independent final BAM/index copies for every library, REDUX and
BAMTOOLS restart sidecars, and pinned-image SAMtools quickcheck. It uses successful
native trace hashes and zero producer exit codes to identify only STAR's
Aligned.out.bam and BWA lane BAM/index products. It never sweeps other work,
follows links, deletes FASTQs, or retires published results, logs or references.
An explicit held case is refused. A durable checkpoint, per-file identity checks,
fsynced journal and retirement marker precede deletion. Missing, changed or
ambiguous evidence fails closed. Repeated cleanup is idempotent.

New Narval runs and explicit native runtime recoveries call this mode only after
native and all selected optional steps succeed. It does not wait for RC2 returns
because final deliverables stay intact. Final BAM/VCF return/cleanup custody is
unchanged. Completed old runs can invoke the same tool independently under Slurm.
A retired raw-work cache cannot be resumed through the native FASTQ launcher;
use the retained final-product checkpoint for later native reprocessing. Optional
recovery entries remain available. Failed/incomplete cases keep alignment caches.

No patient job is cancelled, submitted or cleaned by publishing this release.
Operators first validate on Narval, retire eligible completed intermediates,
then recover incomplete cases through the existing pinned runtime launcher and
batch tool. Preserve original package/native source/resources/work roots.

Validation results will be recorded under tests/results/narval-fully-local/.
Small canaries establish wiring and retention, not full-size Narval performance.
Do not shorten walltimes or increase concurrency until representative recovery.
