# Narval local sorting and intermediate retirement

Use a published native-intake release and the existing run's frozen package.
Do not regenerate input bindings or delete the work tree of an incomplete run.
Native source, references, completed alignment/STAR/ESVEE tasks and cache roots
stay pinned. The runtime overlay changes Narval storage and operational cleanup.

## Validate the installed release

Set `mohcc`, `release` and `validation` to the worker project, exact release and
a new validation output directory. Obtain `native` from the original batch site
JSON. Keep the configured SAMtools image; no network access is needed on compute.

```bash
export WIGITS_TEST_SOURCE_SHA=$(git -C "$release" rev-parse HEAD)
export WIGITS_SLURM_ACCOUNT=def-ghaedi
export NXF_PLUGINS_DIR="$mohcc/resources/nextflow/plugins"
unset WIGITS_TEST_EXECUTOR
sbatch --account=def-ghaedi --wait --export=ALL \
  --output="$mohcc/records/validation/local-final-%j.out" \
  --error="$mohcc/records/validation/local-final-%j.err" \
  "$release/tests/run_narval_local_spill_canary.sbatch" \
  "$release" "$validation" "$native" \
  "$mohcc/resources/containers/quay.io-biocontainers-samtools-1.21--h50ea8bc_0.img"
```

Require `observed.json` PASS, local final output, record preservation, actual
Slurm disk submission and checkpoint-cleanup checks. This target canary proves
admission/wiring, not large-input runtime. The first recovered full-size case is
the performance acceptance test; inspect its actual allocation, local usage,
cache reuse and stage-out before shortening walltime or increasing concurrency.

## Retire a completed case's alignment intermediates

The same command works for any original run directory. Preview omits `--apply`.
Submit apply under Slurm from a directory outside the selected run, with the
existing Apptainer module loaded. It will refuse active case jobs, malformed
queue output, held/incomplete work, missing independent final BAM/index copies,
missing restart sidecars or failed BAM quickcheck. It does not rely on RC2
returns because published deliverables are never deleted by this operation.

```bash
python3 "$release/workflow/cleanup_completed_run.py" --run-dir "$run" \
  --alignment-intermediates-only --samtools-image "$image"
# On a Slurm node after reviewing the preview:
python3 "$release/workflow/cleanup_completed_run.py" --run-dir "$run" \
  --alignment-intermediates-only --samtools-image "$image" --apply
```

Only successful STAR `Aligned.out.bam` and BWA lane BAM/index products identified
by literal native trace hashes are eligible. No recursive size sweep is used.
FASTQs, final products, QC, commands, logs, references, failed cases and their
recovery inputs stay. Checkpoint and journal are under `state/data_management`
and `state/intermediate_cleanup`; `state/retired_work_intermediates.json` makes
the raw-work cache retirement explicit. Do not attempt a native FASTQ resume of
a retired case. Use its final-product restart samplesheet for any later native
reprocessing; optional-only recovery entries remain available.

New Narval runs and explicit runtime recoveries automatically call this cleanup
after native and selected optional steps succeed. Frozen running heads do not
change merely because a release was installed. Final return and delivery-gated
cleanup remain owned by the existing lifecycle.

## Recover an incomplete case

Wait for the previous controller and its children to become terminal. When a
storage-defective sort must be replaced, stop only that case's recorded head;
Nextflow drains/cancels its children. Preserve all files, source bindings and
receipts. Do not submit a second head while a useful old execution is active.

```bash
bash "$release/workflow/run_native_fir.sh" --resume \
  --run-dir "$run" --workflow-dir "$release/workflow" --blood-ch
```

For several cases, use the existing `submit_native_batch.py --resume
--workflow-dir ... --replace-pending` with a CSV containing original `case_id`,
`analysis_id`, `run_directory`. It checks packages/inputs and active children
before replacing only selected pending heads. Existing `resumed_jobs.csv` stops
blind duplicate submissions. Reissue dependent heads in the same selected
recovery plan; old afterok dependencies do not follow replacement head IDs.
Keep two case chains until storage/performance acceptance supports a change.

Whole-local sorting uses `ceil(0.22 * input_GiB + 32)` GiB, capped at760GiB and
verified against allocated node-local free space. There is no shared fallback.
This is an initial empirical allowance, not a guarantee against all input
compression ratios. Do not weaken a failed capacity guard without measurement.
Conservative v1.10.3 walltimes remain during validation; CPU/RAM/buffers and
the native SAMtools module/image remain unchanged.
