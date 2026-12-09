# Oncoanalyser 3.0.1 validation — December 9, 2026

The owner selected validation before the new three-case glioma intake. This is
an isolated candidate, not an activated default or a completed validation.
Existing Frontenac/Fir/Narval packages, references and executions retain their bindings.

Upstream is the official tag `3.0.1`, commit
`20362dbcb24f8625e3266c3da0a811a3795e1c69`, requiring
`hmf_pipeline_resources.38_v3.0.1--3`. The official `prepare_reference`
mode stages only `hmftools`; the genome/index URLs are unchanged and existing
3.0.0 genome assets are reused by explicit paths. Earlier resources stay available.

The release changes REDUX 2.0.5 to 2.0.7, ORANGE 5.0.1 to 5.0.3,
ESVEE 2.0.1 image build 0 to 1, and the MultiQC image/plugin. WGTS now passes
platform-specific MSI models to REDUX and a fusion cohort to ISOFOX. Results
may differ analytically; matching version labels or passing unit tests are insufficient.

## Overlay and configuration review

* Source-value builder: explicit `--upstream-version 3.0.1` pins the new upstream
  SHA and the ORANGE 5.0.3 JAR; the historical 3.0.0 default is preserved.
  Native 5.0.3 still assigns PARTIAL to DEL by default. Keep the coordinate-based
  deletion correction and missing-TINC availability sidecar. No eligibility,
  PDF chapter, font or analytical caller patch is introduced.
* BAM-ready QC subscription: verify its existing source anchors/topic and retain
  it in the derived candidate; it does not alter native analytical modules.
* Lane/RNA resource process names and duplicate marking: review against current
  upstream; keep the existing site policies and original FASTQ lane membership.
* ESVEE: test the newly released image directly, including integer genotype
  attributes; do not carry the older Java shim into this new source by assumption.
* GRIDSS overflow recovery remains explicit, not a default modification.
* Experimental SAGE substitution and QC-eligibility overlays remain excluded.

The preparer can freeze `reference_version` in site.env. Frontenac paths respect
that explicit binding, and the head no longer hard-codes the old version label.
Older profiles without the new key continue to use 3.0.0.

## Required evidence before admission

1. Full wrapper tests and shell syntax checks; retain failures and corrections.
2. Published-source `tests/run_upstream_compatibility_canary.sbatch`, with exact
   `WIGITS_TEST_SOURCE_SHA`, checks both ORANGE JAR APIs/source-value assertions
   and synthetic ESVEE genotype parsing. This is not analytical validation.
3. New reference availability and current-release/driver-panel binding receipt.
4. Native small functional workflow, then a representative completed glioma case
   from retained BAMs into a separate output/work root. Compare native FILTER
   counts/alleles, SV/CN/QC, RNA and source-value/report outputs to its retained
   3.0.0 baseline. This excludes a fresh full-size alignment benchmark; document
   expected model changes and unresolved differences before admitting new cases.
5. Pin the new candidate in the new intake profile only after review. The queue's
   old-stack currency check currently holds analysis; transfers/restoration continue.

Operational evidence is in the project storage records under
`glioma_frontenac_20261209/oncoanalyser_3.0.1_validation/`. Reference job12544574
and image job12544578 were submitted; submission does not prove completion.

Sources: [official release](https://github.com/nf-core/oncoanalyser/releases/tag/3.0.1),
[reference staging](https://nf-co.re/oncoanalyser/3.0.1/docs/usage/#reference-data),
[ORANGE 5.0.3 deletion mapping](https://github.com/hartwigmedical/hmftools/blob/orange-v5.0.3/orange/src/main/java/com/hartwig/hmftools/orange/algo/purple/PurpleInterpreter.java).
