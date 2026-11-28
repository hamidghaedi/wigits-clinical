# MOHCCN minimum RNA laboratory QC

The default is the minimum required assessment, rather than recreation of the
Phase 1 software suite. Owner clarification: 28 November 2026.

| Assessment | Source and treatment |
|---|---|
| RNA read pairs | Gold Cohort Standards Policy v1.3, June 2025, Tier A: minimum 80 million pairs. Sum all original FASTQ lanes before filtering. |
| Base quality | WGTS Guideline v1.1, June 2025, Table 1 full-depth sequencing, MOH-Q column: >75% of bases over Q30 at 2x150 bp. Use base-weighted before-filtering counts. |
| Mapping and duplication | Reuse native STAR logs and RNA Picard duplicate-marking metrics; no additional BAM scan. |
| rRNA, coding fraction and mean insert size | MOH-Q has no fixed RNA thresholds. Its suggested values are <10% rRNA, >25–30% coding and >150 bp mean insert size. Unmeasured quantities remain unavailable; they are not new execution gates. |

The policy defines the 80M unit explicitly as **pairs**, although the guideline
also uses reads/clusters. The policy minimum and the guideline suggestion to
try for 100M are not interchangeable. The <20% historical rRNA value in Table 1
belongs to PR2C, not MOH-Q. WGS duplication/insert thresholds are not imposed on RNA.
Instrument PF/yield/occupancy require supplied instrument/demultiplexing results;
software read survival is not instrument PF. This is technical assessment,
not clinical sign-out or a claim that RNA is biologically robust.

## Minimal implementation

`LAB_RNA_QC` reuses the existing QC-only fastp process for raw counts and Q30,
then renders a report from those small products and native STAR/Picard outputs.
It adds no Falco, RSeQC, flagstat, annotation BED, reference download or new BAM
metric pass. fastp does not write processed FASTQs or alter scientific inputs.
Previously retained matching raw QC can be reused without scanning FASTQs again.
Its before-filtering values retain their original meaning.

If present, native ISOFOX `FragLength50th` is labelled fragment **median**, not
mean insert size. `EnrichedGenePercent` is not rRNA contamination;
`TotalFragments` is genic-only, and spliced fraction is not whole-library coding
fraction. None is substituted for the advisory quantities above.

Future managed execution retains the minimum raw metrics after RNA BAM
preparation, before early input retirement. Existing-case storage/QC entries
use the same stage before BAM staging. A policy with `require_rna_qc=true`
requires the retained RNA receipt before deleting raw inputs or bulk BAM work.
Existing running native packages are unchanged. Historical missing raw QC is
explicitly unavailable, never zero and never reconstructed from processed BAM
qualities. A historical reference is reused only for the same acquisition/run
and library with exactly the current all-lane STAR input-pair count.

## Outputs and run aggregation

Case execution: `analysis/.../stages/rna_qc/`; persistent small products:
`<project>/qc/rna_analyses/<analysis_id>/{metrics.json,report/}`. Library identity
and acquisition run come from the generated case manifest backed by original
laboratory records. RNA and DNA acquisition runs remain distinct.

The existing reusable entry `run_level_multiqc_report.sh ORIGINAL_RUN_ID`
selects RNA for an RNA-only original manifest and aggregates retained metrics.
It reports missing members as PARTIAL and requires `--select SAMPLE=ANALYSIS`
for multiple attempts. Mixed runs require `--assay dna` or `--assay rna`.
No BAM or FASTQ scan is needed for that aggregation. Branding, metadata and
one-library-per-summary-row follow the existing MOHCCN presentation, without
requiring old software panels. Canonical delivery remains
`MOHCCN/<phase>/qc_reports/<original_sequencing_run_id>/`.

fastp requests 4 CPUs/6 GiB with lane-size walltime; rendering requests 1 CPU/6 GiB.
Metric-producing work runs under Slurm. Small retained-file copies are local.
New worker deployment and actual full-size execution are separate from source
publication. No active scientific workflow is changed by publishing this entry.

Primary evidence: coordinator `docs/standards/mohccn/` PDFs named
`mohccn-gold-cohort-standards-policy-v1.3-june-2025.pdf` and
`mohccn-wgts-guideline-v1.1-june-2025.pdf`. Native ISOFOX semantics:
https://github.com/hartwigmedical/hmftools/blob/master/isofox/README.md .
