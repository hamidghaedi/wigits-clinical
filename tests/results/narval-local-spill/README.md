# Narval local-spill validation, 10 December 2026

Published code commit `4b1c2407c52bf9f867786a0672f206d2d7cfa83d` was fetched into
an independent clean checkout. Frontenac Slurm12548278 COMPLETED0:0 in22s.
Inside that allocation, Nextflow26.04.4 used its local executor with the actual
native SAMtools1.21 module/container, forced1MiB buffers and real disk spills.
All100,000 synthetic alignment records are preserved and coordinate-sorted;
DNA_DONE and MAKE_FIXTURE are CACHED. Temporary-prefix symlink points below
node-local Slurm storage, final sorted BAM remains a regular shared-work file,
and the resolved cluster options request33792MiB local disk. No patient payload
was used or changed.

The first attempt12548269 stopped at scheduler admission because Frontenac's
CPU nodes advertise no eligible TmpDisk; it did not execute the corrected sort.
This site difference is not hidden. The successful local-executor test does
NOT establish Narval Slurm disk admission. The same reusable canary defaults
to real Slurm children for the required Narval target test; do not override
WIGITS_TEST_EXECUTOR there. Production transition remains gated on that pass.

Final offline suite:381tests,3skips, all others pass. All63tracked shell sources
pass bash syntax checks. Tests also execute the real launcher with fake external
commands to verify Narval recovery config is last and Fir is unaffected, and
exercise missing/full local storage and protected existing paths.

KQ0003's recorded input3384110726001bytes resolves to663GiB local spill
(`--tmp=678912M`), CPU64/RAM256GiB/time28h retained from the frozen package.
The operator-provided sinfo inventory includes eligible CPU-node capacities
820000/880000MiB; runtime free-space admission still checks actual availability.
Its reported retry11936579 was RUNNING; no patient job was cancelled here.

Private evidence: coordinator `data/storage_records/narval_local_spill_20261210/`,
unit logs `/global/scratch/hpc6049/narval-local-spill-unit-final.log`, and
canary `/global/scratch/hpc6049/narval_local_spill_canary_20261210_r2/observed.json`.
