# native-intake/v1.10.3 — Narval RNA-sort walltime

Narval's node-local spill fix is active, but shared-final BAM I/O remains
variable. KQ0031's808.10GiB STAR BAM reached merge and exited140 after roughly
9h59m in each of two10h attempts. This is consistent with a time limit; actual
Slurm accounting must classify the termination. Exit140 alone is not OOM proof.

This release adds a Narval-only time overlay after frozen case resource configs:
initial hours = round up to2h of max(24,0.012×input-BAM-GiB+4). The existing
single retry receives1.5× the base, rounded up to2h. Above72h stops for review.
KQ0031 requests24h then36h; KQ0010's larger1964.64GiB input requests28h then42h.
CPU, memory, sort buffers, retry/error strategy, local-disk admission, images,
module commands, alignments and callers are unchanged. Fir/Frontenac are unchanged.

Fresh Narval jobs load this through narval_final.config. Explicit native
`--resume --run-dir ORIGINAL --workflow-dir NEW` loads the new runtime overlay
last, preserving the original package, source, references, manifest, cache and
work paths. Successful cached RNA sorting is also preserved; only incomplete
work is eligible to rerun. Do not delete completed STAR/DNA/ESVEE outputs.

The unit suite covers observed input sizes, attempt bounds, ceilings, generic
resource parity and configuration precedence. The reusable published-source
Slurm canary checks real native SAMtools record preservation and time-only cache
reuse, actual Nextflow directive resolution,24→36h synthetic retry behavior,
and recovery after two old10h failures. Long-duration throughput is not itself
benchmarked by the canary. Target production reuse remains to be read back after
owner submission. See tests/results/narval-rna-walltime/README.md for test evidence.
