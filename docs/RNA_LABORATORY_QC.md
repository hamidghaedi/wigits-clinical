# RNA laboratory QC and Phase1 parity

Actual Phase1 references inspected: acquisition runs240906_A01939_0021_BHG7LLDSXC
and260302_A01939_0082_BHW2HFDSXF, their saved MultiQC JSON/HTML/YAML/data ZIPs.
Both contain FastQC-compatible Falco, fastp, samtools flagstat, STAR, RSeQC
read_distribution.py and infer_experiment.py. There is no gene-body coverage,
rRNA contamination or RNA-SeQC module in those actual reports; do not claim
those measurements from this baseline. The old version header was static;
new metric producers retain their actual versions rather than copying it.

New LAB_RNA_QC adds precisely that baseline alongside existing native RNA
duplicate-marking QC. It reuses native STAR logs and Picard metrics, runs
flagstat/RSeQC on the existing RNA BAM, and runs QC-only fastp plus Falco on
every declared raw RNA lane pair before raw retirement. It does not trim,
realign, quantify expression, call fusions or replace ISOFOX. No new scientific
pass threshold or sign-out is introduced. Raw reads and paired fragments are
separate columns; fastp Q30 is base-weighted. STAR input reads for this paired
route are labelled pairs. Original sequencer PF/occupancy cannot be recovered
from these software metrics.

RSeQC reuses the actual Phase1 GRCh38 GENCODEv44 comprehensive BED12 and pinned
5.0.3 image. That is a QC feature annotation, explicitly labelled, not a change
to the native Hartwig STAR/ISOFOX reference/GENCODEv38 analysis. Both are GRCh38
primary coordinates; no old genome index or annotation is silently substituted
into scientific alignment. Resources are configured per worker beneath project
resources/qc and resources/containers. Reference/model payloads never go in releases.

Case output: analysis/.../stages/rna_qc/results/<case>/; retained cache:
project/qc/rna_analyses/<analysis_id>/{metrics.json,report/}. The report and all
producer files, native STAR and duplicate-marking metrics are retained. The
case manifest identifies the RNA library and its own acquisition run. The cache
is distinct from DNA QC; RNA libraries are never put into the DNA summary table.

The same run_level_multiqc_report.sh ORIGINAL_RUN_ID automatically selects RNA
when the original laboratory manifest describes an RNA sequencing run. It
aggregates only retained metrics, reports missing libraries as PARTIAL and
requires --select SAMPLE=ANALYSIS for multiple attempts. It never silently
chooses the latest attempt. Run report layout, network logo/styles/header and
native QC plots follow Phase1, with explicit raw-unavailable notes for historical
inputs retired before QC was retained. Missing raw Q30 is not zero and is not
inferred from recalibrated BAM quality. Missing native logs are disclosed for
historical recovery; no alignment is started merely to recover a log.

Future managed runs call RNA QC after RNA BAM preparation, before early raw
cleanup and before downstream callers. Existing-case storage/QC entries call
it before BAM staging. With require_rna_qc=true, direct raw retirement and
BAM/bulk cleanup also require the retained RNA receipt. Native DNA and CH/neo
completion alone cannot release the RNA inputs under this policy. New worker
policy/profile deployment and actual execution receipts are recorded separately.
Running native jobs and their frozen source/configuration remain unchanged.

Resource requests are stage-specific: fastp4CPU/6GiB, Falco2CPU/6GiB (two mates
processed concurrently), samtools4CPU/6GiB, RSeQC1CPU/16GiB, rendering1CPU/6GiB.
RSeQC uses its single-thread implementation rather than requesting64 cores;
walltime scales with the task BAM size, raw QC with its lane FASTQ size. These
initial allowances are not a full-size runtime guarantee. All metric-producing
work runs as Slurm tasks. Reused logs and small metrics copy locally only.

Sources: https://rseqc.sourceforge.net/ and https://github.com/smithlabcode/falco .
The pinned Phase1 worker commands are coordinator scripts/workers/rseqc_worker.sh
and falco_worker.sh. Core RNA calling/quantification output definitions remain
native; QC representation and custody are separate from scientific review.
