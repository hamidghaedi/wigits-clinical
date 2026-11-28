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
