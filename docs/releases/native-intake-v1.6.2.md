# Native intake v1.6.2 — reuse and atomic retention

Owner archive retries7036119/7036120 again failed in deliverable retention,
leaving a272-byte JSON source receipt and a2901-byte RNA metrics source with
zero-byte retained copies. The original files and analytical results remain
intact. Actual project quota is below its block/inode limits; both small Slurm
and Globus writes passed. The underlying intermittent Errno122 is unproven.

The maintained retention helper now:

- Reuses ordinary retained files whose size and nanosecond mtime match the
  source, like a normal metadata-based copy check. No BAM scan or hash is added.
- Copies changed files to a unique temporary file beside the destination and
  replaces the destination only after successful copying. A failed copy leaves
  the old retained file intact and removes only its own temporary file.
- Keeps project group/setgid inheritance. Already-correct directory modes are
  not rewritten on every traversal.
- Uses unique temporary files for project JSON metadata and names the exact
  source and destination in any copy error.

This fixes redundant and destructive overwrite behavior. It does not prove the
Lustre quota error is resolved. Existing scratch results, frozen releases,
scientific code, BAM custody gates and QC methods remain unchanged. The same
owner launcher/entries are used; no case-specific operational helper is added.
Running jobs retain their original v1.6.1 binding. KQ0113 remains outside archive
and cleanup scope. A component delivery is not target archival success.

Validation:277 unit tests pass (3 existing skips), including unchanged-file
reuse, failed partial-copy preservation, existing-object rejection, atomic JSON
write failure and destination-symlink handling. Shared-project Slurm12517806
completed0:0 in29seconds on pushed fd472af: real project group inheritance,
unchanged inode reuse, changed-file inode replacement and source preservation.
Only synthetic bytes were used. No patient archive ran under this version
during these tests. Existing v1.6.1 jobs and their source remain untouched.
