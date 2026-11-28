# Native intake v1.4.0 — Fir data management

Owner direction November28: keep the native tools and report contents, retire
processing replicas early, retain restart products, and return final BAM/index
pairs through temporary Fir nearline storage to the established RC2 layout.

Implemented in [Fir data management](../FIR_DATA_MANAGEMENT.md):

- Native alignment/REDUX/BAMTOOLS checkpoint with complete REDUX sidecars and RNA QC.
- Per-case laboratory QC using existing metric producers and presentation.
- Early exact-input/closed-stage bulk retirement after retained QC; no NAS raw-copy
  searches or extra bulk hashing. Shared active consumers prevent input retirement.
- Native existing-output intake preserves downstream tools; ordinary resume and
  explicit checkpoint restart remain distinct.
- Independent Slurm storage stages use Globus without a compute nearline mount:
  nearline staging releases scratch, RC2 return continues separately, successful
  whole-pair return permits nearline deletion. No tar/CRAM conversion.
- Persistent compact analytical/native/CH/neo/review evidence and transfer journals.
- Standalone run-level MultiQC discovers original laboratory membership, warns
  about missing libraries, requires explicit selection among duplicate attempts,
  and reads only retained metric artifacts.
- Generic completed-case QC/storage bootstrap; optional-failed cases support QC-only
  retirement of consumed FASTQs without marking BAM archival eligible.
- Worker Globus executable/authentication is preflighted before new managed analysis.

Validation: 243 unit tests pass with three existing skips; 14 pytest feature tests
and three adapter tests pass. Slurm12516998 completed0:0: per-case and run MultiQC,
two libraries each, retained metrics only, no BAM/FASTQ reads. Slurm12517000
completed0:0: native existing-output checkpoint intake with RNA-QC hook, zero
alignment/REDUX tasks. A 52-byte synthetic Globus transport test completed Fir
project→nearline→RC2 staging, and removed only its own temporary files. It used
central authenticated Globus, not Fir compute authentication. Source canary files
and completed real analysis products were not modified by these tests.

This is a published component from `codex/fir-data-management`, based on current
main plus the released v1.3.0 component. Main promotion retains the normal PR policy.
Existing heads/packages retain their original versions. Deployment and an actual
managed full-case scientific comparison are separate from these bounded tests.
Runtime records remain external; coordinator QC receipt names exact paths/tasks.

Follow-up Slurm12517003 also completed0:0 after adding retained RNA STAR QC;
the case/run tables still contain exactly the two DNA libraries, with RNA plots
kept outside DNA General Statistics. Owner-confirmed Fir Globus now resides at
`/home/ghaedi/globus_env/bin/globus`; bind it directly and isolate host Python
environment variables. A reusable compute preflight remains the first worker
execution step, separate from the completed Frontenac/transport tests.
