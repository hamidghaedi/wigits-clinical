# Native intake v1.8.1 — preserve cached legacy work with current runtime

Owner asks to resume eight RUN19 cases with their existing original FASTQs and
completed work, using the latest runtime and at most two admitted cases. Their
frozen1.3 packages must not be overwritten or regenerated.

The maintained native launcher accepts explicit --resume --workflow-dir with
--run-dir or the original manifest/site.env. It submits the current head entry
while keeping the original scientific wrapper, resources, source and cache. A
selected --task-config applies only its named runtime recovery. Previous head
metadata survives under state/attempts/. Optional-entry behavior is preserved.

Optional --storage-policy freezes separate current storage/site inputs and starts
a login watcher. Only after native and all selected extensions succeed does the
current helper adopt the existing BAMs/QC, generate/reuse required laboratory
metrics and request login-managed nearline/RC2 transfer. No native/CH/neo step is
rerun by the storage adoption. No completion is invented on an analysis failure.
The historical whole-run event hook is suppressed in this selected path.

329 unit tests pass (3 existing skips), including4 new legacy-resume tests and
a current-head completion/storage handoff regression;41 shell syntax checks pass.
Tests preserve original package/cached payloads, exercise original scientific
entry selection, stop adoption on native/optional failure, and retain previous
head metadata. Slurm12524683 COMPLETED0:0/2s from published clean
`f00a5ff24e0da1e63d49e55723bde054560635b0`; all4 legacy-resume tests pass
with synthetic science/storage stubs. No owner pipeline was launched. Existing v1.8.0 noop/locking/custody behavior
remains. No worker pipeline was submitted, canceled or cleaned by development.
