# RNA laboratory QC: MOHCCN criteria and RSeQC diagnostics

Owner direction, 28 November 2026: retain the MOHCCN minimum criteria and add
RSeQC as an additional diagnostic layer. Its measurements do not create new
pass/fail thresholds or change native scientific analysis.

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

## Implementation

`LAB_RNA_QC` reuses the existing QC-only fastp process for raw counts and Q30,
then renders a report from those small products and native STAR/Picard outputs.
The additional RSeQC layer reads the existing RNA BAM through task symlinks;
it writes small metrics, logs and plots. No Falco or separate flagstat task is
added. fastp does not write processed FASTQs or alter scientific inputs.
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
requiring unrelated old software panels. Canonical delivery remains
`MOHCCN/<phase>/qc_reports/<original_sequencing_run_id>/`.

## Additional RSeQC suite

The seven selected modules match the documented nf-core/rnaseq default set:
`bam_stat`, `inner_distance`, `infer_experiment`, `junction_annotation`,
`junction_saturation`, `read_distribution` and `read_duplication`.
Reference: https://nf-co.re/rnaseq/3.28.0/parameters/#rseqc_modules . This is a
public workflow precedent, not evidence that every MOHCCN centre uses this set.
Tool semantics: https://rseqc.sourceforge.net/ .

Use existing pinned `rseqc-5.0.3.sif`, isolated from host Python packages.
The existing Phase1 GRCh38 GENCODE v44 comprehensive BED12 is a separately
labelled QC annotation. It matches the assembly, but is not the native STAR/
ISOFOX GENCODE v38 reference and does not replace it. These diagnostics should
not be mistaken for exact native-annotation counts. No expression, fusion,
caller, reference-index or variant-selection change is introduced.

Each module is a separate single-threaded Slurm task. Walltime scales with RNA
BAM size; duplication/saturation receive larger memory allowances. These are
initial allowances, not full-size worker performance guarantees. Native RSeQC
sampling defaults are retained; no external downsampling is introduced. Raw
read-pair/Q30 totals remain full-lane values, distinct from sampled diagnostics.
`read_distribution` tag assignment is not a whole-library coding or rRNA fraction.
No new rRNA percentage is inferred by adding this suite.

`rna_qc.rseqc_enabled` defaults true in the new component; explicit false keeps
the minimum route. `rna_qc.rseqc_modules` can select a documented subset. Keep
this list in the worker cleanup policy so old minimum-only receipts cannot
permit deletion before the newly requested diagnostics are retained.
The reusable case helper recognises older receipts, reuses their small raw/native
QC products, and adds RSeQC without rerunning alignment or raw FASTQ QC.
A complete matching receipt skips repeat computation. Run aggregation uses
retained products only; older caches without RSeQC are disclosed and cannot
silently gain measurements from another analysis. Running frozen workflows stay
unchanged; use the new helper on existing BAMs or select it for future packages.

fastp requests 4 CPUs/6 GiB with lane-size walltime; rendering requests 1 CPU/6 GiB.
Metric-producing work runs under Slurm. Small retained-file copies are local.
New worker deployment and actual full-size execution are separate from source
publication. No active scientific workflow is changed by publishing this entry.

Primary evidence: coordinator `docs/standards/mohccn/` PDFs named
`mohccn-gold-cohort-standards-policy-v1.3-june-2025.pdf` and
`mohccn-wgts-guideline-v1.1-june-2025.pdf`. Native ISOFOX semantics:
https://github.com/hartwigmedical/hmftools/blob/master/isofox/README.md .

## Existing BAMs, without storage or cleanup

Use the maintained entry with an existing generated case manifest and accessible
RNA BAM/index. This submits only QC; it never invokes data management, archival
or deletion, and never restarts alignment/callers. Existing matching raw metrics
are reused; historical absence remains explicit. In the owner worker shell:

```bash
export WIGITS_WORKFLOW_DIR="$mohcc/releases/WiGiTS/native-intake-v1.6.0/workflow"
sbatch --account=def-ghaedi --export=ALL \
  "$WIGITS_WORKFLOW_DIR/run_rna_laboratory_qc.sbatch" \
  --existing "$run" "$policy"
```

`$mohcc`, `$run` and `$policy` select the worker project, existing analysis and
its QC/storage policy. No case-specific script is needed. Historical native
STAR/Picard outputs are reused from retained metadata/cache or unique original
task files. Missing or ambiguous logs remain unavailable; no realignment is used
to recover them. For full storage retries, select the same component through
the existing data-management entry after successful QC retention.
