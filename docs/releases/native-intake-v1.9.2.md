# Native intake v1.9.2: explicit Fir alignment recovery

This release adds an opt-in operational recovery for intact, frozen native
cases. It changes neither Oncoanalyser 3.0.0 science, references, CPU64, RAM,
scientific scripts nor selected CH/neo features. It does not resubmit any case
automatically and does not change another site's defaults.

Use the existing launcher:

```bash
bash "$mohcc/releases/WiGiTS/native-intake-v1.9.2/workflow/run_native_fir.sh" \
  --resume --run-dir "$original_run" \
  --workflow-dir "$mohcc/releases/WiGiTS/native-intake-v1.9.2/workflow" \
  --fir-recovery --star-min-hours 12
```

The launcher verifies the frozen Fir site, preserves its package/work directory,
adds temporary fc30622/fc30628 exclusions to existing literal Fir exclusions,
and records the selected policy. `--recovery-exclude-nodes` accepts a reviewed
replacement list. Review the temporary exclusion after Alliance confirms health;
this does not diagnose or repair a node. Retired caches are rejected.

The explicit task overlay retains the input-sized BWA initial walltime and
gives STAR the greater of its original input-derived walltime or a configurable
12-hour floor. One retry receives 1.5 times that allowance, rounded up, within
Fir's 168-hour ceiling. For the reviewed inputs this means STAR12/18h and
BWA5/8h. This is a conservative allowance, not a promised turnaround.

The native retryable exit set is preserved. For missing/unknown exit status,
the helper requires an exact numeric job ID captured before execution and one
matching Slurm allocation record. Only TIMEOUT, NODE_FAIL, BOOT_FAIL or PREEMPTED
permits retry. Cancellation, tool errors, missing/ambiguous accounting and query
failures finish with an error. maxRetries remains one. No scheduler mutation or
new monitoring daemon is used. Task-local diagnostic files retain job/node,
effective CPU/RAM/time and classification evidence.

Before optional execution first starts, a Fir recovery selects the current
tested CH/neo metadata dispatcher with the frozen original options. That source
choice is persisted. Any existing optional cache retains its original source;
completed optional work is never switched to another pipeline. The temporary
Fir placement policy also applies to these optional children.

The overlay changes scheduler directives and beforeScript only. Scientific
commands remain unchanged to preserve task-cache identities. Existing explicit
Java17 ESVEE and node-local RNA-sort recovery are included unchanged. The
coordinator's reusable native-batch v1.4.0 forwards this option, checks all
declared input files before submission and maintains two afterok chains, with
a new submission ledger instead of overwriting the earlier attempt.

Validation: helper/classifier unit tests, existing launcher/resume regression
tests and the synthetic Slurm canary in
`tests/run_fir_alignment_recovery_canary.sbatch`. The canary executes the real
pinned Nextflow engine, seeds two alignment tasks and a somatic sentinel, then
resumes with the overlay and adds one failing/retried task of each alignment
type. Required outcomes are three cached successful tasks, one retry per new
task, unchanged CPU/RAM and correct first/retry times. Patient execution and
full-size runtime remain owner-run, separate from synthetic verification.

References: [Nextflow cache/resume](https://docs.seqera.io/nextflow/cache-and-resume),
[dynamic error strategy](https://docs.seqera.io/nextflow/reference/process/directives/error-strategy),
[Slurm job states](https://slurm.schedmd.com/job_state_codes.html).

Verified on 7 December 2026: 344 workflow unit tests passed (three existing
skips), and 23 coordinator batch tests passed. Slurm canary 12535128 completed
0:0 in 11 seconds using published source
`1beb8d2fde0880b34a217187cf9f6d446cfa2079`: three successful native-shaped tasks
cached unchanged, two deliberate exit-140 failures retried once, STAR12/18h and
BWA5/8h, CPU64 and RAM144/176GiB unchanged. An unchanged-resume control also
cached all three tasks. Earlier development canaries exposed Nextflow26 config
v2 syntax restrictions and a synthetic sentinel lacking retained cache context;
these were corrected before release. No patient tasks ran during validation.
