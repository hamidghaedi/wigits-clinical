# MultiQC header dates

DNA and RNA laboratory/case report headers display known Run Date and Report
Date values as `YYYY-MM-DD`. The shared `workflow/report_dates.py` formatter is
staged explicitly into both Nextflow report tasks. Laboratory slash dates use
the established month/day/year convention; ISO dates and ISO timestamps retain
their source calendar date. Repeated equivalent date strings are collapsed.
Missing, invalid or unfamiliar values remain visible without invented dates.

Formatting creates a display copy of the metadata. Original manifests,
provenance, run IDs, batch IDs, report-date selection and QC metrics are unchanged.
This source change does not rewrite published HTML or modify frozen active runs.

Validation on December22 used the retained metrics for
`20261214_LH00868_0036_A23TW53LT3`. Against the unchanged native-intake/v1.11.2
renderer, the only changed configuration field was `report_header_info`:
Run Date changed from `12/14/2026` to `2026-12-14`; Report Date remained
`2026-12-19`. All QC data were identical.53 focused tests passed. The private
comparison is in the coordinator's
`data/storage_records/multiqc_date_format_20261222/REVIEW.json`.

Release selection and any refresh of an existing accepted report remain
explicit operations; preserve its original report and evidence when refreshing.

For existing reports, `report_dates.py --manifest MANIFEST --metrics DIRECTORY
--output NEW_MANIFEST` prepares explicit fastp/insert/coverage reuse bindings for
the same released LAB_RUN_QC entry. It retains original dates in
`source_run_metadata`, refuses missing metrics and never reads BAMs or FASTQs.
This supports a header-only refresh with the original renderer/template while
newer source renderers use the shared formatter directly.
