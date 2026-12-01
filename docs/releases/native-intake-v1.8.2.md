# Native intake v1.8.2 — finish legacy resume storage without raw-input dependence

Follow-up validation of v1.8.1 identified two lifecycle details: historical
--existing completion needed exact FASTQ retirement after retained case QC, and
a subsequent storage retry must not re-enter scientific intake after those
inputs are retired. The current head now honors the completed-analysis marker
before input/resource/scientific commands and selects QC/storage or already-
staged readiness waiting. The existing storage entry retires consumed FASTQs
only after selected science and case DNA/RNA QC have completed.

Native source/resources/work/cache stay original. Permission/task retry and
nearline/RC2 custody gates remain. No user case was submitted, canceled, copied
or deleted by validation. 330 unit tests pass (3 existing skips), including the
completed-science/no-input restart;41 shell syntax checks pass. Slurm12524688 COMPLETED0:0/1s from pushed clean
`7ad58ddec1df24eca3446cb667ef89f8806b3cfb`: all5 legacy-resume tests pass
with synthetic science/storage stubs, including post-retirement storage-only
recovery. No production analysis or cleanup was run.
