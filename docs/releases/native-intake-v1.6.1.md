# Native intake v1.6.1 — project retention and retry

Fir QC calculations completed, but three storage entries failed on small writes.
The failed project files belonged to `ghaedi`; their parent directories had
mode0750 and group `def-ghaedi`. Python `copytree` had copied scratch directory
modes onto project, removing setgid inheritance. The owner's group quota report
showed free project bytes and inodes. No project data deletion is required to
correct this metadata fault.

Retention now creates/repairs only the destination directory chain and copied
files under the configured project root. It preserves project group/setgid and
copies file contents/metadata without importing scratch directory modes. Existing
failed zero-byte metadata files are re-grouped before rewriting. BAM exclusions,
scientific products, scratch release gates and nearline/RC2 mappings are unchanged.

The existing RNA helper retries delivery from retained report/metrics when its
complete receipt is current. It no longer silently skips a failed stage after
successful metric retention. No RSeQC, coverage or scientific job is rerun.

Use the same owner-operated `run_data_management.sbatch --existing` entry with
the new `WIGITS_WORKFLOW_DIR`; keep original run directories and optional recovery
arguments. KQ0113 remains QC-only and outside archive/cleanup scope. A published
component and successful source tests do not establish target archival success.

Validation:272 unit tests pass (3 existing skips). Shared-project Slurm test
12517741 completed0:0 in9seconds against pushed source e7e7bc7. It reproduces
stripped setgid and personal-group destination files, then repairs both during
copy/retry. All destination files retain actual project GID6050, distinct from
primary GID6049; source modes remain unchanged. Only synthetic bytes were read.
The source fix does not establish successful Fir BAM archival.
