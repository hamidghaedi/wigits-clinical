# native-intake/v1.10.1 — CH review recovery

The CH review table's binomial upper-tail calculation could overflow converting a large integer coefficient to float at a high-depth tumour site. The caller, PAVE annotation and curation could already have completed. The probability now uses log-space starting mass and decreasing recurrences; rare upper tails are summed directly instead of subtracting a near-one CDF. The statistical test, 0.01 decision threshold, panel and classification rules are unchanged. No new Python dependency is required.

The existing launcher adds `--entry ch-review --existing-ch DIR`. It runs only `REVIEW_EXISTING_CH:BLOOD_CH_REVIEW` in Nextflow (2 CPUs, 4 GiB, 30 minutes), staging the small curated TSV, summary, annotated VCF and provenance. It does not stage BAM links or invoke native analysis, CH callers or RNA prediction. It retains the frozen original case/genome/resource binding and rejects mismatched identities, a non-blood normal and incomplete curation. The controller defaults to four hours and accepts the usual `--controller-time` override.

Successful review copies the completed CH products into a new canonical optional-results directory, retains the previous aggregate status, and refreshes the aggregate using the unchanged RNA completion receipt. Existing published CH outputs are protected. Recovery head receipts live under `extensions/recovery/<installed release>/ch-review`; old optional recovery entries retain their original arguments, namespaces and cache behavior.

Run on the worker login node, using its published release and original run:

```bash
bash "$workflow/run_native_fir.sh" --entry ch-review \
  --run-dir "$run" --workflow-dir "$workflow" --existing-ch "$existing_ch"
```

After this head succeeds, use the existing QC/storage-only entry with `--recovery-run "$run/extensions/recovery/native-intake-v1.10.1/ch-review"` and an `afterok` dependency on its head job. Start/reuse the maintained storage watcher on the login node; all Globus operations remain on that node. Do not use a native reanalysis to repair this failure, and do not mark QC/return complete from the CH receipt alone.

Validation includes independent small-distribution and high-depth/rare-tail numerical references, preserved source/curation/RNA evidence, guarded/idempotent adoption, original optional-entry regression tests, and the reusable published-source Nextflow/Slurm canary `tests/run_ch_review_recovery_canary.sbatch`. This release does not change a worker's default upstream stack or require a 3.0.1 reference download for review of an already completed 3.0.0 case.
