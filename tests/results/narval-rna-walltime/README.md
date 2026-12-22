# Narval RNA-sort walltime validation

Tested executable source:31f5873fa11daa965560e77da0e95315d134ab30.
Published-source Frontenac Slurm12561912 COMPLETED0:0 in42seconds, using
Nextflow26.04.4 and the exact native SAMtools1.21 module/container from the
validated Oncoanalyser3.0.1 source. Nested executor is local inside the Slurm
allocation: no production patient tasks or long-duration benchmark were run.

- Native SAMtools preserved100,000synthetic records and coordinate sorting.
- Adding only the time overlay kept the successful native sort, input fixture
  and unrelated completed task CACHED.
- Actual Nextflow directives matched the shared Python preview for small/large
  sparse inputs. Generic CPU, memory, buffers and other RNA stage rules stayed.
- Synthetic existing-retry requests were24h then36h, both64CPU/112GiB.
- After two simulated old10h failures, a native-resume fixture succeeded with
  attempt1/24h/64CPU/112GiB, preserving the original work/cache root.
-385Python unit tests ran successfully with3skips;56shell syntax checks passed.

Earlier candidate55d8143 passed native equivalence/cache/directive checks but
Slurm12561908 FAILED before retry testing because the fixture declared process
directives after its output block. Only that test fixture was corrected; the
candidate was never released or deployed. Final12561912passed every check.

This proves directive precedence, retry/resume behavior and cache retention on
synthetic inputs; it does not guarantee that a particular patient completes in
24hours. Production KQ0031 has not been resumed by the coordinator. Narval local
spill admission was separately target-tested in v1.10.2; this release changes time
only. Keep KQ0047 running and verify actual cached counts after owner recovery.
