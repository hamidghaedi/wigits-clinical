# Native intake v1.9.4: complete Narval startup JVM binding

The offline startup probe now binds the read-only Alliance CVMFS software tree
into the ESVEE container, alongside the pinned JDK17 and Java shim. The JDK
requires its ELF loader and shared libraries from that tree. Binding only the
JDK prevented startup, although the production ESVEE config already bound CVMFS.

The probe still checks native ESVEE2.0.1 before the full offline Nextflow help
check. No patient analysis is submitted by the probe. Native scientific code,
containers, references, resource requests and production ESVEE config stay
unchanged. Frozen v1.9.3 source and failed run directories remain preserved.

Regression coverage asserts the CVMFS bind in the actual probe command. Target
Narval compute validation must pass before the two authorized cases are admitted.
