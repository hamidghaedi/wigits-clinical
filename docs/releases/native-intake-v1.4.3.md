# Native intake v1.4.3 — historical QC before archival

Correct native STAR filename handling: Log.final.out is unprefixed. The three
v1.4.2 owner storage jobs stopped at this metadata lookup before staging any BAM.
Globus compute preflight succeeded. Historical archival now retains per-case
BAM-based laboratory metrics before staging, through the existing QC workflow.
Explicit historical missing-FASTQ handling keeps raw counts/Q30 unavailable;
future managed analyses still require all-lane raw QC before deleting inputs.
Preserve coverage SD/NSD and median insert in the displayed summary, without
changing pass thresholds, scientific analysis, producer settings or branding.
No running native workflow or source BAM is modified. Resubmit only the failed
storage operations with this release; current raw retirement is already done.

Validation:251 unit tests pass with3 existing skips. Real Slurm rendering
12517046 completed0:0 in2m14: two case rows and two run rows from existing
retained measurements, deliberately absent BAM/FASTQ paths, no metric producer
rerun. Both finalizers pass; raw yield/Q30 are blank and explicitly disclosed,
SD/NSD retain measured values. The test validates rendering/reuse, not full
Fir coverage computation or successful staging. Original live science is intact.
