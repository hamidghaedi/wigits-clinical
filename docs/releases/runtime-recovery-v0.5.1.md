# Runtime recovery v0.5.1

Preserves the tested v0.5.0 Java17/RNA-time recovery. Correct actual Globus
installation semantics: the Java shim lands as0640, so the maintained launcher
restores its owner execute bit before using the task config. No content, JAR,
scientific settings or frozen package is changed.233 tests pass(3 existing
skips), including a worker-copy simulation starting with0640. The existing
Slurm compatibility/config tests12517286/88/89 still apply; no scientific job
has been launched. See [generic commands and evidence](../ESVEE_RUNTIME_RECOVERY.md).
