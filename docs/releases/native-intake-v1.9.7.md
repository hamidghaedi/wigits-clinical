# Native intake v1.9.7: cache-preserving Fir coverage-QC recovery

Fir's two completed analyses failed only in Parabricks bammetrics coverage QC:
KQ0116/0118 exceeded96/128GiB. The old depth/size map is preserved byte-for-byte
as a workflow input so successful tasks retain cache identity. A Fir-only final
process directive gives coverage>70x, BAM>128GiB or unknown-depth inputs at least
256GiB initially. Demonstrated lower-load normal requests remain unchanged.
One scheduler-confirmed OOM may double the request, with a minimum256GiB and
maximum512GiB; maxRetries1. A ceiling request is not retried at the same size.

CPU32, time allowance, BQ20/MQ20, coverage cap250, command, intervals and tool
image are unchanged. Exit255 alone never triggers retry. The helper requires
the current task's captured numeric Slurm ID and a unique exact allocation row
OUT_OF_MEMORY. Other failures, missing/ambiguous accounting and exhausted budgets
finish. Slurm allocation/batch MaxRSS evidence is retained without labelling
missing observations as zero. These allowances are conservative recovery bounds,
not a claim that mean depth explains memory or that512GiB always suffices.

The existing laboratory launcher selects the new policy only on Fir and uses
the pinned current runtime even when it sources a frozen old case environment.
The existing resource reporter now discovers the QC trace and collects accounting
on success or failure; reporter failure cannot change the QC exit status. No new
polling daemon, input scan, changed metric or worker-only override is introduced.

The standard native resume/storage entry detects completed-science receipts and
runs only QC/storage. Preserved QC caches are resumed; then retention, RNA QC,
input/work retirement, nearline staging and RC2 return follow existing custody
gates. Globus stays on the login node. The six cancelled cases can be submitted
behind the recovered heads through the existing two afterok chains and a new
ledger. Original source/packages, optional settings, BAMs and successful work stay.
KQ0113 is excluded. Other workers and active Narval runs retain their releases.

Validation includes exact-OOM classifier tests, QC exit preservation, resource
report discovery, existing legacy completed-science shortcut tests, and a real
Nextflow Slurm canary importing the prior released and current production
LAB_WGS_METRICS process. Synthetic pbrun/accounting fixtures test22cached old
successful tasks and two256->512GiB retries, with unchangedCPU/time/commands.
Actual large-BAM execution follows owner submission on Fir, separate from canary.
