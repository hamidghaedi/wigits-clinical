# Native intake v1.5.0 — minimum RNA laboratory QC

Owner clarification 28 November: measure the MOHCCN requirements, rather than
reproduce the Phase 1 tool suite. Retain all-lane raw RNA read pairs and
base-weighted before-filtering Q30 with existing QC-only fastp. Reuse native
STAR and Picard duplicate metrics; retain available native ISOFOX fragment
median with its actual meaning. No Falco, RSeQC, flagstat or extra BAM scan,
annotation BED, container download or scientific threshold change.

[The minimum RNA QC contract](../RNA_LABORATORY_QC.md) distinguishes the
Gold Cohort Tier A minimum of 80 million pairs, the MOH-Q sequencing guideline
of >75% bases at Q30, and RNA advisory quantities with no fixed Queen's cutoff.
Missing rRNA/coding measurements are explicitly unavailable; native enriched
or genic counts are never relabelled as those quantities.

Managed runs retain the minimum metrics before input retirement. Historical
storage retries use the same helper before BAM staging, with explicit missing
raw-QC handling or matched original raw metrics. The existing run-level command
aggregates retained RNA metrics using original laboratory run membership.
Mixed DNA/RNA runs require explicit assay selection; multiple attempts require
operator selection. Standalone aggregation binds Fir/Narval site settings.
Existing scientific workflows and frozen packages are unchanged.

Validation: 260 unit tests pass, with 3 existing skips. Real Slurm minimum raw
route head 12517083 completed 0:0 in 1m37: 21,703 BAM-derived **test-only** read
pairs, fastp plus retained-file copy and rendering, one summary row. These
fixture qualities are not original sequencer-Q30 evidence for a patient.
Minimum retained-reference head 12517084 completed 0:0 in 1m07: two exact
summary rows, no BAM/FASTQ scan or metric calculation. Both tests used pushed
8cc400c; subsequent worker-binding change 93443eb is covered by Fir/Narval
shell integration tests. No Falco/RSeQC/flagstat tasks or panels were produced.
These tests validate producers/representation and reuse, not full-size worker
runtime, cohort completion or scientific clearance. Worker deployment and
owner execution are recorded separately by the coordinator.
