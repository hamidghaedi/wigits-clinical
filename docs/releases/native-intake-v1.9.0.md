# Native intake v1.9.0 — optional metadata and recovery

Replaces lazy JSON maps with eager nested maps/lists and passes independent
metadata at each optional task boundary. This fixes the exposed shared-metadata
hazard at Nextflow task hashing; caller parameters, filters, resources and
analytical tool/reference bindings are unchanged.

The reusable launcher accepts `--entry optional --run-dir ORIGINAL_RUN
--workflow-dir PINNED_WORKFLOW`. It runs the original selected CH/neo branches
only after a native completion receipt, preserving its package, results and cache.
It refuses a still-active original controller. Existing export/prediction inputs
remain reserved for the narrower neo entries. Native alignment/calling is never
invoked. Recovery receipts/results use `extensions/recovery/native-intake-v1.9.0/ENTRY/`;
older recovery directories remain intact. `--resume` reuses this recovery's own cache.

Routine original-FASTQ runs also receive the eager/independent metadata fix when
new packages explicitly select this release. Running/frozen packages are unchanged.

Validation:333 Python unit tests pass (3 existing skips); shell syntax checks
pass. Slurm metadata validation is recorded after execution. The canary parses an existing real metadata plan, asserts no lazy
objects or nested branch aliases, then runs the production optional entry three
times with local stub commands (9tasks), without accessing BAMs or generating
scientific results. Full-size optional recovery remains a separate execution.
