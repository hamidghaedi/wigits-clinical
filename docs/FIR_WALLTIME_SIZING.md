# Fir input-adjusted walltimes

`native-intake/v1.11.1` adds `fir-measured-v1` to the existing resource builder.
Only newly prepared Fir packages from this release select it by default through
`conf/fir_paths.env`. Narval explicitly clears this Fir setting. Other workers
retain their previous policy. Existing frozen packages, completed work and
running jobs are not edited or rebound. This release also contains the published
v1.10.4 Narval local-sort/cleanup fix and v1.11.0 optional BAM-read recovery.

The workload proxy is unchanged: ceil(sum(primary reads /250million)) when
verified paired counts exist, otherwise ceil(sum(compressed input GiB)/10).
A pair-stage uses tumour+normal; REDUX uses its own sample; VirusBreakend uses
tumour; BAMTOOLS/CIDER use the existing largest-library allowance; SAGE_APPEND
uses max(tumour,RNA). No FASTQ/BAM payload scan or extra read count is required.

Initial hours = ceil(max(minimum hours, hours per workload unit × workload)).
The existing single retry receives ceil(1.5 × initial hours). This does not add
retries or change the upstream error strategy. Requests above168hours stop for
review rather than being silently truncated. These are conservative allowances,
not fitted runtime predictions or guaranteed queue improvements.

| Stage | Minimum hours | Hours per workload unit |
|---|---:|---:|
| REDUX |4|0.20|
| SAGE somatic |4|0.15|
| SAGE germline |2|0.12|
| ESVEE |4|0.20|
| VirusBreakend |16|0.40|
| AMBER |2|0.06|
| COBALT |2|0.08|
| BAMTOOLS / CIDER |2|0.08|
| LILAC / PURPLE |2|0.06|
| SAGE_APPEND / LINX visualiser |2|0.08|

For example,240GiB tumour+100GiB normal gives34pair units: SAGE somatic6h
(previously52h), ESVEE7h (68h), tumour REDUX5h (36h), and VirusBreakend16h (48h).
The task's CPU and memory values remain exactly the same.

The reviewed Fir accounting covers the six full native cases completed in the
December8–10 recovery batch (KQ0121–KQ0126), plus QC-only recoveries KQ0116/0118.
Successful native task maxima were REDUX35.1min (12tasks), SAGE somatic45.9min,
ESVEE17.4min and VirusBreakend34.9min (6tasks each). Their initial floors exceed
twice these observed maxima. The16h viral floor also retains margin over an
older13h21min observation. Failed attempts and queue waits are excluded from
these runtime comparisons. Accounting and source records remain in the private
`data/storage_records/fir_diagnostic_review_20261214/` coordinator evidence.
This is not a controlled scaling experiment; unusual complexity can still
require a reviewed allowance.

CPU, RAM, heaps, scientific commands, containers and retry count are unchanged.
In particular the Fir WGS-QC256GiB high/unknown-load floor and512GiB cap for one
confirmed-OOM retry are retained byte-for-byte. Alignment lanes and RNA stages
retain their existing separate input-adjusted policies. The controller walltime
and case concurrency are unchanged. Do not infer memory utilisation from
peak-RSS-hours: that is an upper-envelope comparison, not integrated usage.

The existing builder accepts `--walltime-policy legacy|fir-measured-v1`; an
explicit argument overrides `WIGITS_WALLTIME_POLICY`. The generated evidence
records the selected policy and per-stage input workloads/initial hours.
Use the normal manifest preparer and launcher for new cases. Do not regenerate
resource configs in existing runs to activate this prospective policy.

Verification: Python tests check time-only changes, site isolation, monotonic
sizing and bounds. `tests/run_fir_walltime_canary.sbatch` runs real Nextflow
under Slurm with metadata-only local fixture tasks, verifies REDUX/SAGE retry
requests, and requires all three unchanged commands to remain CACHED after the
walltime update. It is not a full-patient performance benchmark.

A dynamic time directive needs a saved Nextflow task context to reuse an older
static-time cache entry. The cache canary uses metadata-dependent outputs, as
the native SAGE module does. A deliberately context-free development fixture
exposed this limitation; unchanged hashes alone are not sufficient proof of
cache reuse. Never retrofit this new config into existing frozen executions.
