# Fir data management

Native intake v1.8.2 provides an explicitly selected Fir storage policy. Existing
packages, completed analyses, source FASTQs on RC2 and old archive contracts are
unchanged. The native caller/reference/resource settings remain those in v1.3.0.
This is a new execution route, not a rewrite of an old run or automatic recovery
of a failed batch.

```mermaid
flowchart TD
  A[Canonical FASTQs and original lab manifest] --> B[Native alignment, REDUX and BAMTOOLS]
  B --> C[Retain BAMs, REDUX sidecars and RNA QC]
  C --> D[Per-case laboratory QC]
  D --> E[Delete consumed scratch FASTQs and preparation intermediates]
  E --> F[Native downstream tools, ORANGE and selected CH / neo extensions]
  F --> G[Retain compact results on scratch]
  G --> H[Login nohup controller: Globus BAM / index copies to nearline]
  H --> I[Delete scratch BAMs and completed bulk work; release case slot]
  I --> J[Same login controller: Globus return to RC2]
  J --> K[Delete temporary nearline BAM / index copies]
```

## Login-node storage coordination

Globus runs on the worker login node under **nohup**, without tmux or a compute
allocation. The owner-operated native launcher starts one watcher for a newly
prepared managed case after submitting its analysis head. The preparer records
`WIGITS_STORAGE_CONTROLLER=login-nohup` in its new site.env; existing frozen
packages are unchanged. The watcher waits for the compute job to write
`state/data_management/stage_request.json`. It then stages BAMs to nearline,
releases eligible scratch products and writes `stage_released.json`. The analysis
head can finish and admit its dependent case while the login controller returns
BAMs from nearline to RC2. All scientific work and heavy QC remain on Slurm.
No compute-side SSH, Globus CLI/API call or storage sbatch is needed.

The same existing entry starts an immediate historical archive on a login node:

```bash
bash "$WIGITS_WORKFLOW_DIR/run_data_management.sbatch" --stage "$run" "$policy"
```

For a completed nearline stage with a failed RC2 return:

```bash
bash "$WIGITS_WORKFLOW_DIR/run_data_management.sbatch" \
  --return-only "$run" "$policy" --retry-failed
```

Both commands start nohup automatically and return the controller PID/host/log
record. Do not prepend sbatch or nohup yourself. The controller owns one per-run
lock; a second invocation returns the active record instead of duplicating work.
Logs live in `RUN/logs/storage-login-*.log`; current state is
`RUN/state/data_management/login_controller.json`. stdin is closed and both
output streams are redirected. All credentials stay on that worker.

nohup survives SSH logout/SIGHUP, not a login-node reboot or forced termination.
Repeat the same entry to restart after interruption; it reuses saved requests,
active/successful task IDs and custody receipts. No service/cron or SSH connection
to another worker is installed. A storage failure changes its own status, not the
native completion receipt. A confirmed failed analysis head stops a watcher before
storage readiness; temporary accounting unavailability does not stop analysis.
Direct Globus CLI actions reject a SLURM_JOB_ID environment with an explanation.

Heavy historical QC can still run under Slurm. First start the login watcher:

```bash
bash "$WIGITS_WORKFLOW_DIR/run_data_management.sbatch" --watch "$run" "$policy"
sbatch --account=def-ghaedi --export=ALL \
  "$WIGITS_WORKFLOW_DIR/run_data_management.sbatch" --existing "$run" "$policy"
```

The QC head only writes/awaits the local storage request when QC completes; it
never contacts Globus. For an already-completed QC/nearline stage use return-only
instead. KQ0113 or any unfinished optional work remains outside archival scope.

## Retrying a failed RC2 return

Use the reusable storage entry; this does not launch analysis or QC:

```bash
export WIGITS_WORKFLOW_DIR="$mohcc/releases/WiGiTS/native-intake-v1.8.2/workflow"
export WIGITS_QC_PYTHON=/home/ghaedi/miniforge3/bin/python
bash "$WIGITS_WORKFLOW_DIR/run_data_management.sbatch" \
  --return-only "$run" "$mohcc/config/fir_cleanup.json" --retry-failed
```

Set `mohcc` to the canonical project root and `run` to the existing analysis
folder. This entry requires the existing return plan, completion/RNA-QC receipts
and matching successful nearline staging receipts. It does not copy retained
results again, regenerate metrics, scan/delete scratch work or restage BAMs.
A FAILED/CANCELED RC2 task requires explicit `--retry-failed`: the old request,
submission ID and terminal status are retained beneath
`state/data_management/attempts/rc2_task/<old-task-id>/`, then a new submission ID
and task are created. An ACTIVE/INACTIVE/SUCCEEDED task is reused, never duplicated.
An uncertain POST keeps its saved request for idempotent resubmission.

`PERMISSION_DENIED` while a task is active records its latest error event,
requests cancellation of that task only, and exits with copies retained.
If cancellation is not yet terminal, a subsequent invocation continues to reuse
that task rather than creating a duplicate. Transient faults are allowed to
recover; fault count alone is not a reason to cancel. Startup/progress/error
messages are flushed immediately to the storage job logs.

`globus_transfer_timeout_seconds` defaults to23 hours. New tasks have an explicit
Globus deadline and the wait loop is bounded too. This controls the transfer
budget, independently of the300-second per-command CLI deadline; no Slurm
allocation or walltime is required for the login controller.
Whole-task SUCCEEDED is still required before deleting nearline BAM/BAI files;
a permission failure, cancellation or wait expiry never writes returned.json.

Before retrying, correct the **endpoint process user's** Unix/ACL permissions
on the mapped sample directories and existing files. Ownership by a different
user alone is not proof of denied access. Preserve file owners and use the filesystem’s supported permission model.
RC2 /mnt/CHIDATA is NFS4 and rejected POSIX setfacl; the owner restored access
with group hghaedi, group rwx/setgid on the exact sample directories and group rw
on existing mapped BAM/BAI files. A NAS refusal may require server administration;
do not apply recursive chmod/chown or weaken export restrictions. Globus Connect Personal
also needs the destination permitted for writing in its existing Accessible
Directories settings; changing Unix ACLs cannot override a read-only endpoint rule.
See [Globus task status](https://docs.globus.org/api/transfer/task/) and
[GCP directory permissions](https://docs.globus.org/globus-connect-personal/install/linux/).
Do not change unrelated endpoint access, credentials or running transfers.

## Globus CLI deadline — November30 correction

`globus_timeout_seconds` in the worker policy now controls every Globus CLI
invocation, including identity preflight, root access and transfer/status calls.
The default is300 seconds. Owner's authenticated Fir CLI took94 seconds to
answer, exceeding the previous60-second identity check; this is not evidence
of expired credentials. No login, token changes, automatic retries or changed
transfer/custody rules are introduced. A real nonzero CLI/authentication error
still fails immediately. A timeout identifies this policy field in its message.
This is a per-command deadline, not an overall transfer duration. The patch
leaves native analysis, RNA sort, source inputs and completed QC unchanged.
See [component release](releases/native-intake-v1.7.1.md).

## Runtime storage, November29 revision

Fir runtime writes use policy `output_root=/scratch/ghaedi/mohcc`, including
`qc/analyses`, `qc/rna_analyses`, `qc/runs`, staged phase QC HTMLs and
`deliverables/<pipeline_version_analysis_id>/<tumour_run>/<patient>/`.
`deliverables_root` must be beneath that output root. Native results/work/logs
already use scratch. Project storage retains source, reference/container assets,
shared configuration and original laboratory manifests. No runtime deliverable
copy to project is required before nearline staging. This avoids the reported
intermittent project EDQUOT path; it does not repair Lustre itself.

Completed legacy DNA/RNA QC under project is read-only input: the retry copies
its small cache to scratch and rebinds paths, then retries HTML delivery without
recalculating metrics. Run aggregation reads both roots, deduplicating the same
analysis ID while preserving warnings for genuinely different analyses. Old
project deliverables are left intact. Existing configurations without
`output_root` keep their prior behavior; deploy the explicit Fir policy with
this release. Retained compact scratch products are protected from bulk work
cleanup, but remain subject to the site's scratch policy until externally
archived. The nearline/RC2 success gates and per-library NAS paths are unchanged.

## Select for new work

Install the released workflow as usual. Copy
`workflow/conf/fir_data_management.example.json` to project
`config/data_management.json`, binding `workflow_directory` to this released workflow and `site_config` to the exact source profile
used for the new packages. Add its absolute path as `data_management` in that
shared native site JSON. The normal original-laboratory preparer projects it into
`site.env`; the normal launcher freezes it as `package/data_management.json`.
Only packages containing this file use the new route. Never edit old site.env,
package symlinks or completed analysis to opt it in retrospectively.

An isolated native-source overlay restores retained STAR and duplicate-marking
QC to native MultiQC on a restart from RNA BAM. It changes no caller, annotation,
reference or scientific setting. The published native source at
79cd1147dbf92665711aaf35397f66a59f305248 is the input. The patch anchor is the
REDUX boundary in `workflows/wgts.nf`; original source stays intact. A prepared
pinned source can be bound with `managed_native_source` in the policy. Otherwise
`managed_native.py source` prepares one isolated clean clone per base/hook. Keep
its metadata with the execution. Native existing-output inputs (`redux_dir`,
`bamtools_dir`, RNA `bam`/`bai`) follow the upstream 3.0.0 `docs/usage.md` sections
"REDUX alignments", "Starting from existing outputs" and manual process selection.

## Early retirement and restart

Native preparation is a separate successful invocation with
`--processes_manual alignment,redux,bamtools`. Retain independent published copies
and every REDUX BQR/jitter/microsatellite/duplicate-frequency sidecar. Retain measured
RNA STAR/duplicate-marking QC. Per-case lab QC uses unchanged QC-only fastp,
Parabricks bammetrics (32 CPUs, MAPQ/baseQ20, cap250), BAMTOOLS duplicate flags,
and Picard insert-size metrics. Native RNA metrics accompany the per-case report.

Once this stage and its QC succeed, the exact FASTQs named by the generated case
SSOT and closed-stage bulk intermediates are retired. The owner confirms original
raw copies remain elsewhere: there is no NAS/nearline source search or bulk hash
pass. A FASTQ still referenced by another active/pending enrolled analysis stays
on scratch. Retain commands, versions, traces, logs and deletion journal. No task
from the closed preparation stage is still running at this boundary.

`state/data_management/restart.csv` starts native downstream work without repeating
alignment or REDUX. It is an explicit native existing-output restart, distinct from
ordinary `-resume`. Keep the downstream work/cache while it is incomplete; remove
bulk products only when consumers close. A stored checkpoint skips preparation on
a managed resume. No CRAM is created. Stage-one RNA QC is restored to downstream
native MultiQC, including when native alignment subworkflows skip existing BAMs.

## Nearline is a temporary return relay

The login-node `run_data_management.sbatch --stage RUN POLICY` uses authenticated
Globus API transfers, not a compute-node `/nearline` mount. The owner explicitly
permits loose BAM/index temporary staging. One bounded transfer contains the
selected case's BAMs/indexes, without tar or recompression. It records a saved
submission ID/request and task receipt, with normal Globus checksum verification.
There is no additional full-content hash. A failed/unfinished copy never permits
source removal.

After nearline copy success, remove scratch BAM/index replicas and completed bulk
native/extension work. The case controller waits for the stage_released.json receipt,
not for tape migration or RC2 return. The login controller continues the return;
its task ID/state survives process exit. Nearline tape residency is not assumed
or required; if migration occurs first, Globus may have to recall the file.

Return destinations are explicit per acquisition run and laboratory sample:
`/mnt/CHIDATA/projects/MOHCCN/analysis/alignments/<run>/<sample>/<sample>.analysis_ready.bam`
and `.bam.bai`. Tumour, normal and RNA keep their own runs. Latest RC2 listings on
November28 confirmed these roots and names. Existing replacement is an explicit
Fir policy field. Globus may replace each mapped file; a BAM/index pair is not an
atomic multi-file transaction, so coordinate replacement with NAS readers.
The former Frontenac-only rsync return helper is not repurposed silently.

After **the whole RC2 transfer succeeds**, remove only the explicitly staged
nearline files. A failed return retains nearline copies and its saved task. Retry
only this reusable storage entry, preserving the completed analysis:

```bash
bash "$WIGITS_WORKFLOW_DIR/run_data_management.sbatch" \
  --return-only /scratch/ghaedi/mohcc/analysis/WiGiTS/VERSION/ANALYSIS \
  /path/to/frozen/package/data_management.json --retry-failed
```

The managed launcher preflights the configured Globus CLI and authenticated
identity before submission; it stops before analysis if unavailable. Keep the
Globus CLI authenticated on the execution host; no package installation
or credentials are shipped. Interrupted jobs reuse saved transfer IDs. The policy
is currently Fir-only; Narval/Nibi/Frontenac settings are not silently enabled.
Use `fir_data_management.py transfer --run-dir RUN --config POLICY` for a preview.
Only `--apply` transfers/deletes; it additionally requires the managed selected-
analysis completion marker. Old runs are not falsely marked complete by this tool.

## Retained objects

The policy-selected compact deliverables folder stores native and extension results,
reports, all VCFs/CN/SV/RNA tables, selected/exported evidence, REDUX sidecars,
source manifests, stage logs and receipts. Final BAM/index custody moves from
scratch to nearline to RC2 and is recorded in `returned.json`. No identity/QC
hold or scientific-review status is cleared by transfer/cleanup.

## Post-hoc run-level report

```bash
export WIGITS_WORKFLOW_DIR=/path/to/released/workflow
export WIGITS_DATA_MANAGEMENT_CONFIG=/path/to/shared/data_management.json
bash "$WIGITS_WORKFLOW_DIR/run_level_multiqc_report.sh" ORIGINAL_RUN_ID
```

This submits a Slurm job. It reads original lab CSVs through the maintained intake
normalisation and gathers project `qc/analyses/*/metrics.json`, selecting only
libraries from this acquisition run. Per-case results span different tumour and
normal sequencing runs; they are not mistaken for a sequencing-run cohort.
Missing libraries produce a conspicuous PARTIAL warning/list. Multiple attempts
for one library stop with the candidate analysis IDs; select explicitly:
`--select LAB_SAMPLE_ID=ANALYSIS_ID`. It does not choose the newest timestamp.

The same existing Phase1 logo/styles, metrics and plots are reused. All heavy QC
runs per case before early cleanup; run aggregation reuses only small artifacts.
It does not recall/scan a BAM or FASTQ. Per-case and run HTMLs are staged through
the existing stager into project `<phase>/qc_reports/<original_run>/` with distinct
case filenames. Off-worker copying to central archive/Laptop_sync remains the
existing delivery mechanism; worker publication alone is not a Drive receipt.
Do not retire the old full-run dispatcher in frozen packages. Managed invocations
suppress its hook locally and retain original-manifest membership for manual QC.

## Admission and failure

Use two **afterok** chains for new managed batches. The head waits for scratch
release; native or storage failure stops its chain instead of admitting the next
case into the same quota failure. Other chains may continue. Independent RC2 return
failure remains recoverable without rerunning scientific work. This is not a dynamic
scheduler or a guarantee that two full preparations fit every worker quota.

## Existing completed or partially completed cases

Use the same released implementation without changing the old package or native
results:

```bash
bash "$WIGITS_WORKFLOW_DIR/run_data_management.sbatch" --watch EXISTING_RUN POLICY_JSON
sbatch --account=def-ghaedi --export=ALL \
  "$WIGITS_WORKFLOW_DIR/bootstrap_fir_storage.sbatch" EXISTING_RUN POLICY_JSON
```

This collects per-case lab QC, records the existing native alignment checkpoint,
retires consumed processing FASTQs, and stages completed BAMs for return. It
requires the original native completion receipt. Archival additionally requires
the original selected-analysis head COMPLETED/0:0. For native-complete cases with
an unresolved optional extension, add `--qc-only`: BAMs and downstream work stay
while FASTQs can retire after QC. There is no alignment/caller invocation and no
rewriting of old source bindings. If an old failed head has recovered branches
under another head, it needs an explicit supported completion binding before
BAM archival; this tool never invents that success.

## Fir Globus runtime confirmed by owner, November28

Bind `/home/ghaedi/globus_env/bin/globus` directly. The owner reports a fresh
home-directory environment using Alliance Python3.12.4, globus-cli3.41.0 and
globus-sdk4.3.0, with successful identity/task listing. The former working
`scratch/blca_atlas/software/globus_env3` environment was removed by the owner’s
other tool. Do not fall back to the old scratch location or the RC2-only helper
venv. Credentials stay in the owner’s existing Globus store; none are transferred.

Globus uses login-node networking. Optional read-only preflight runs there:

```bash
bash "$WIGITS_WORKFLOW_DIR/run_data_management.sbatch" --preflight POLICY_JSON
```

It checks the configured executable, authenticated identity and both transfer roots
from the login node. It does not submit a transfer or delete data. Authentication
may need normal renewal later; submitted Globus transfers run independently of
the login terminal, while dependent cleanup still requires its controller/job.

## Completed-case space recovery (v1.4.2)

Use `fir_data_management.py retire-inputs --case PATIENT --config POLICY --apply`
for an already native-complete historical analysis. This first retains compact
results, existing QC, VCFs, logs, source manifests and recovery outputs on project,
then deletes only the exact original processing FASTQs in the case manifest.
It performs no new QC, BAM/FASTQ scan, NAS search, alignment or variant calling.
Active original/recovery heads and shared active inputs block retirement. BAMs
and all work files remain at this step; native completion is required even when
an optional neo branch subsequently failed. Without --apply it is a preview.
`--case` resolves one existing analysis through generated manifests; multiple
attempts stop and require an explicit --run-dir. It never picks the newest.

For whole-case completion, first start the login --watch entry as above,
then submit the existing heavy-QC Slurm entry with
`--existing-case PATIENT POLICY`. It adopts existing alignment metadata and uses
the original successful head. If the original head failed only in an optional
branch, pass `--recovery-run ORIGINAL_RUN/extensions/recovery/VERSION/ENTRY`:
that exact recovery head must be COMPLETED/0:0, both selected feature statuses
must be complete, and the original native completion receipt must be present.
Original/recovery head IDs and packages are preserved. The tool does not turn
a failed optional case into an archival success.

It stages BAMs/indexes to nearline, then releases their scratch copies and bulk
work (including completed recovery work), then the login controller continues the independent RC2
return. Failed staging preserves BAMs/work; failed return preserves
nearline. No new per-case metrics job is needed to reclaim this historical data.
Future managed executions retain their existing preparation/QC boundaries.

Set `deliverables_root` in the policy to project `mohcc/deliverables`. Compact
outputs then use `deliverables/WiGiTS_<source-version>_<analysis-id>/<tumour-run>/<patient>/`.
The analysis ID provides the existing date/attempt uniqueness; resume keeps its
same directory. Normal/RNA BAM returns still use their own acquisition runs.
Policies without this field retain their old destination for compatibility.
No old directory migration is implied. The specific execution commands and case
membership belong to the coordinator receipt, not a case-specific helper.

## Required QC retained before historical BAM staging (v1.4.3)

The native STAR process emits the literal Log.final.out. Existing-case discovery
now accepts that single native STAR log within a one-case run; it does not
require a sample prefix. MarkDuplicates still binds the laboratory RNA sample.

Before an existing-case archive job can move BAMs or clear bulk work, it runs
the same per-case lab QC and retains its metrics.json and producer files on
project. This generates missing Parabricks WGS coverage and Picard insert
metrics and preserves BAMTOOLS alignment/duplication, available STAR/duplication
metrics and the case report. Run-level aggregation reuses those small products.
It performs no alignment, caller or patient-report rerun. Failed QC prevents
BAM/work deletion; completed coverage/insert outputs can be resumed.

Historical FASTQs already retired may lack saved raw QC. Only the explicit
historical command can allow that condition: it supplies no partial raw lane
counts, reports raw yield/Q30 unavailable, and still computes BAM-derived QC.
It never labels recalibrated BAM qualities as original raw Q30. New managed
analyses retain strict all-lane fastp before cleanup. Run aggregation preserves
the unavailability reason, without starting a FASTQ/BAM re-analysis.

Coverage SD and its clearly defined SD/mean ratio (NSD) and median insert size
are now visible alongside existing metrics when present in the source tables.
No new acceptance cutoff is introduced. The old Phase1 report's Picard
MarkDuplicates/GC-bias/per-cycle diagnostics are not mislabelled as BAMTOOLS or
raw fastp results; source-specific methods remain explicit. Instrument PF,
occupancy and undetermined reads need the sequencer/demultiplexing outputs.

## Project permissions and storage retries

`native-intake/v1.6.1` keeps destination project group and setgid on retained
directories instead of importing scratch directory modes. Existing wrong-group
files are repaired only within selected retention destinations. A group quota
report showing free space does not establish that a personal-group file can be
written. The ordinary storage retry reuses completed QC and retries RNA report
delivery from retained products; no separate case-specific recovery script is
required. See [the correction](releases/native-intake-v1.6.1.md).

`native-intake/v1.6.2` further reuses size/mtime-matching retained files and
replaces changed files atomically. Project JSON receipts also use unique
temporary files. Failed writes preserve the previous destination and include
exact copy paths. This is copy safety and reuse, not an established repair for
intermittent Lustre quota errors. Existing scientific/QC results and running
jobs remain pinned. Use the same existing-case archive entry for a failed case.

## Resume a frozen legacy native execution with current runtime/storage

```bash
bash "$mohcc/scripts/run_native_fir.sh" --resume --run-dir "$run" \
  --workflow-dir "$mohcc/releases/WiGiTS/native-intake-v1.8.2/workflow" \
  --task-config "$mohcc/releases/WiGiTS/native-intake-v1.8.2/workflow/conf/esvee_java17_recovery.config" \
  --storage-policy "$mohcc/config/fir_cleanup.json"
```

This selects the current submission entry and explicitly scoped runtime fixes,
while preserving the original package/workflow, scientific source, inputs,
resource renderer, run/work directory and Nextflow cache. It never invokes the
manifest preparer. Preserve successful task files; actual CACHED reuse must be
checked after the owner starts the head. The overlay changes ESVEE Java and RNA
sort I/O/resources; do not apply it to an already-completed affected task unless
that task’s rerun is intended. Completed DNA alignments/REDUX are unaffected.

The current storage policy and its site profile are frozen separately beneath
state/recovery/<runtime-version>/; the original package remains unchanged. A login
watcher starts for the resumed head. After native and all selected optional work
exit successfully, the current helper records completion, retains the completed
BAM checkpoint and generates/reuses required case DNA/RNA QC under Slurm. The old
run-level event hook is suppressed for this selected adoption. Only then can the
login worker stage BAMs, retire the exact consumed FASTQs/bulk work and return to
RC2. Analysis failure never adopts outputs or triggers cleanup. Previous head
metadata is preserved under state/attempts/<previous-head>/. No re-alignment or
variant rerun is requested by adoption; incomplete/failed tasks run normally.

Completed legacy science is never re-entered on a later storage retry: the
analysis_completed.json receipt switches the current head to QC/storage only,
or readiness/warm-release waiting if BAMs have already reached nearline. After
case DNA/RNA QC is retained, the exact consumed FASTQ replicas are retired before
nearline staging admits the next case. Failed science/optional/QC never reaches
that retirement. This lets storage recovery proceed after FASTQs have gone.
