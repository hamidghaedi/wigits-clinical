# native-intake/v1.11.2 — HLA field widths and BAM-recovery resources

The shared optional layer preserves two- and three-digit HLA protein fields.
Compact native NEO names are resolved using the same case's canonical LILAC
calls; ambiguous mappings are rejected rather than truncating or changing an
allele. KQ0042 `C*07:298` and Narval KQ0053 `B*07:370` exposed the old two-digit
restriction. No native HLA calling, variant selection or ranking rule changes.

The installed pVACtools image now supplies an explicit per-allele/model support
ledger before prediction. Unsupported combinations remain recorded. An allele
unsupported by every selected model blocks prediction; no surrogate allele is
invented. pVACtools 5.4.0 supports C*07:298 in all three selected models; B*07:370
is supported by MHCflurry/MHCflurryEL but not MHCnuggetsI (read-only Slurm12571646).

Optional basic BAM-read recovery uses an input-sized process allocation rather
than hard-coded8CPU/16GiB/12h directives that override generic site defaults.
Default16CPUs; RAM32GiB per commenced128GiB of BAM, bounded32–128GiB;
time ceil(BAM GiB/16)+6h, bounded12–72h. The193,333,859,887-byte normal BAM
receives64GiB/18h. `--recovery_cpus`, `--recovery_memory_gb` and
`--recovery_hours` explicitly override these allowances. These are conservative
admission envelopes after a measured16GiB OOM, not a validated memory-scaling
model or evidence of the allocator's underlying peak cause. Automatic retries
remain disabled. Allocation provenance accompanies successful recovery.

Basic single-pass semantics, unpaired-read safeguards, source preservation,
native caller/reference/container bindings, alignment resources, current
executions and existing completion/return holds remain unchanged. Recover only
failed optional work from completed native results; normal read recovery is a
separate existing entry. Full native cache is not rerun by optional recovery.

Publication and validation receipts are retained under
`tests/results/glioma-recovery/` and the coordinator's private recovery records.
