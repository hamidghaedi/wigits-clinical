# Monitoring a native run in Seqera

The reusable launcher accepts `--monitor`. It retains the selected Nextflow
module, scientific configuration, references and Slurm task resources. It adds
CLI telemetry to the approved private MOHCC workspace, with a pinned cached
`nf-tower@1.28.1` plugin (requires Nextflow26.04 or later). Monitoring is opt-in;
existing running controllers cannot be attached retrospectively.

Use the cluster's existing private `$HOME/.config/mohcc/seqera.env`, owned by
you with mode600, containing `TOWER_ACCESS_TOKEN` and
`TOWER_WORKSPACE_ID=208589473373456`. Do not put credentials in manifests,
releases or commands, and do not transfer another worker's token. The launcher
checks the existing binding without printing its contents. Run without `bash -x`.

Fir/Frontenac controllers can use ordinary Slurm submission with `--monitor`.
Narval compute nodes cannot reach Seqera: use `--controller login --monitor`
inside a persistent `tmux` session on a healthy login node. Only the lightweight
Nextflow controller stays there; the native executor still submits every
scientific task to Slurm. Login mode does not accept Slurm dependencies or an
existing Slurm allocation. Keep the tmux session alive until completion. Its
logs and exit status are recorded in the same analysis directory. An exclusive
run lock prevents another launcher from starting while this controller runs.

```bash
mohcc=/project/def-ghaedi/$USER/mohcc
monitor_workflow="$mohcc/releases/WiGiTS/native-intake-v1.3.2/workflow"
# Within tmux, after preparing a case or correcting a stopped attempt:
export NXF_OFFLINE=true
bash "$monitor_workflow/run_native_fir.sh" \
  --manifest "$mohcc/file_manifests/$analysis/samplesheet.csv" \
  --config "$mohcc/file_manifests/$analysis/site.env" \
  --resume --controller login --monitor
```

Set `analysis` to the existing analysis ID; omit `--resume` for a new execution.
Use the published release's launcher for an old frozen package. It forwards
monitoring configuration to the existing native source and retains that
package's exact workflow, options, input files and analysis directory. It does
not regenerate manifests or switch the scientific release. New packages using
v1.3.2 also monitor optional CH/neo execution; optional scripts in old frozen
packages retain their original unmonitored behavior.

The plugin must already be cached beneath the project's
`resources/nextflow/plugins/nf-tower-1.28.1/` when offline mode is selected.
The native `nf-schema@2.7.2` plugin remains alongside it. Offline mode prevents
profile/plugin/update downloads; a login controller can still send telemetry.
No cloud launch, Tower Agent, new compute environment or file-browser setup is
required. Genomic analysis stays on the worker; workflow metadata is sent to
the previously approved private workspace.

[Dashboard](https://cloud.seqera.io/orgs/mohcc-queens-qaedi65/workspaces/mohcc-monitoring/watch)

References: [Nextflow CLI](https://docs.seqera.io/nextflow/reference/cli/run),
[environment and offline settings](https://docs.seqera.io/nextflow/reference/env-vars).
Earlier owner approval and per-worker pilot evidence are in the coordinator's
`docs/SEQERA_MONITORING_PILOT.md` (30August2026).
