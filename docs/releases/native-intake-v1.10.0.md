# native-intake/v1.10.0 — Oncoanalyser 3.0.1 support

This component supports explicitly selected new Frontenac packages with official
Oncoanalyser3.0.1 and HMF3.0.1--3. The owner requested validation before admitting
KQ0035/KQ0036/KQ0038 and subsequently authorized submission as their inputs land.
Existing worker defaults, frozen packages, jobs, resources and reports are unchanged.
No main merge is included; the component is pinned on the published feature branch.

The maintained source-value builder accepts `--upstream-version 3.0.1`, pins
upstream20362dbcb24f8625e3266c3da0a811a3795e1c69 and ORANGE5.0.3. Historical
3.0.0 behavior remains the default. The preparer freezes an explicit reference
version, Frontenac site paths respect it, and the head uses the selected version.
Caller selection, QC eligibility and native report chapters/fonts are unchanged.

## Validation completed December10

* 363 wrapper tests run, 3 existing skips;60shell checks pass.
* Official HMF staging12544574 completed0:0;58 configured resource paths present.
  Existing compatible genome/index assets reused without modification. Fresh
  official release check December10 still selects3.0.1/HMF3.0.1--3.
* Image/runtime staging12544578 completed0:0. Published-source12544586 completed
  0:0/13s: both ORANGE APIs compile,19source-value assertions per JAR and200
  synthetic ESVEE genotype parses pass.
* Native minimal original-FASTQ DNA/RNA workflow12544587 completed0:0/21m34s,
  all42tasks successful, including new REDUX/MSI, ESVEE, ISOFOX, ORANGE and MultiQC.
* Isolated representative KQ0004 BAM-based workflow12544590 completed0:0/2h14m56s.
  It regenerated REDUX TSV/MSI measurements without rerunning alignments or
  duplicate marking. All six original BAM/index identities remain unchanged.
* Read-only Slurm comparison12546403/12546405 passed. SAGE209969records/16859PASS
  and PURPLE16859records/12962PASS are unchanged; exact allele/FILTER maps agree.
  The allele-key comparison collapses repeated VCF keys; its counts are explicitly
  distinct from the full record counts. All six reported variants are preserved.
* Purity0.92/ploidy2.06, QC PASS, TMB4.4243/Mb, MSI0.1186/Mb/MSS, HRD and all
  eight driver-CNV entries are preserved. DEL display ranges now retain the agreed
  coordinate-based correction, and absent TINC stays unavailable.
* ESVEE has two fewer PASS breakend records, one fewer SV event. Inspection of
  raw/unfiltered records shows the two prior representations at chr7:49779851/
  49878530 and chr7:49779852/49878531 now coincide at the latter coordinates;
  the second pair is explicitly `dedup`. This explains SV576->575, two CN segments
  and associated IDs/plot/CUPPA feature differences. Same ESVEE JAR SHA256 and
  six relevant PON/fusion/repeat/unmap resource hashes; exact assembly variability
  is not attributed to a specific runtime change. Reported drivers are preserved.
* ISOFOX pass-fusion rows2922->722. All2198 lost distinct junction keys have
  explicit COHORT filtering in the new output, consistent with upstream enabling
  its fusion-cohort resource. Gene/transcript expression, summary and ORANGE RNA
  content are unchanged. This is an expected analytical change, not equivalence
  of the unfiltered fusion tables. No new fusion driver was reported.
* Native11-page PDF renders; first page visually reviewed. The validation BAM
  fixture omitted the old diagnosis/date context, explaining those header-only
  differences; this fixture is not a clinical report replacement.

Evidence: project records `glioma_frontenac_20261209/oncoanalyser_3.0.1_validation/`.
Initial failed unit/canary attempts and the corrected published retries are retained.
SV metadata extraction completed before one diagnostic shell failed CVMFS setup;
its separate image-comparison retry12546408 completed0:0. RNA filter review12546409
completed0:0. These were diagnostic jobs, not patient analysis failures.

This is scoped software/release compatibility validation on one representative
completed case plus the native small test, not clinical assay validation or a
cohort-wide accuracy claim. Main promotion still follows the normal review policy;
GitHub integration PR creation returned403, so no PR or merge is claimed.
