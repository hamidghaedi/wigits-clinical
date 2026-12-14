# Native intake v1.11.0: optional basic BAM-read recovery

Adds `workflow/recover_fastqs.nf`, using the existing `prepare_full_fastqs.py`
with explicit `--verification basic`. Existing full verification remains its
unchanged default; existing frozen native runs are unaffected.

Basic recovery runs samtools quickcheck and saves the header, then one
collate/fastq conversion with OQ preferred over QUAL. Secondary/supplementary
records are excluded; primary unmapped and duplicate reads remain included.
Unpaired/other primary reads are preserved as plain FASTQs and stop paired-only
release if nonempty. Only the first paired headers and source file metadata are
checked afterward. There is no full source flagstat, FASTQ reread, payload hash,
original-read count or original-FASTQ equivalence claim. Conversion errors stop
the workflow. Source BAMs are read-only; completed outputs are copied to the
explicit existing staging destination without overwriting files.

Run the optional entry from the released source with the versioned Frontenac
recovery config, `--bam`, `--sample`, `--outdir`, and the existing Python path.
Its successful scheduler completion can be an `afterok` prerequisite for the
ordinary full-native launcher. Recovered reads are explicitly BAM-derived and
realigned using the cohort reference. The native caller stack is unchanged.
