# Narval fully local sorting validation

Executable source a556578e511b291a4bfc4169eca5a0f84f94dd3a.
Published-source Frontenac Slurm12563468 COMPLETED0:0 in18seconds.
Nextflow26.04.4 and the exact native SAMtools1.21 module/image from validated
Oncoanalyser3.0.1; local nested executor inside a scheduled allocation.
All100000records preserved, coordinate sort, local final BAM, rsync stage-out,
input symlink preserved, DNA/input/native sort CACHED on repeated resume.
Real BAM/index cleanup fixture retains final products, logs and checkpoint.
409Python tests ran successfully with3skips;64shell syntax checks passed.

Initial unpublished candidate canary12563464 failed because Nextflow's
beforeScript precedes its scratch-directory cd. The guard now validates the
actual allocated NXF_SCRATCH path, tested by the successful final canary.
No patient run used the failed candidate. No full-size performance benchmark
or Narval scheduler disk admission was performed by this Frontenac test.
Narval's target canary must pass before operator recovery. Walltime stays
conservative pending representative full-size performance evidence.
