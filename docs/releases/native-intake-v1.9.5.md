# Native intake v1.9.5: serialize LINX visualisation

LINX2.3.1 submits all configuration/data writers and then image readers to the
same executor without waiting for every writer. With64plotting workers, image
creation can read partial configs or data files that are not ready. KQ0002
failed with Circos no_housekeeping and missing karyotype errors; both inputs
were present and complete in the retained failed task afterwards.

A single LINX_VISUALISER worker makes the executor finish its queued writers
before image readers. New input resource plans select one CPU only for this
plotting process. Frozen recoveries load the shared
workflow/conf/linx_visualisation_serial.config after their original resources.
Native LINX JAR, data, caller algorithms, alignment CPUs, memory and walltime
allowances remain unchanged. No missing plots are suppressed or replaced.

The released synthetic Nextflow canary checks both fresh generated configuration
and an original64CPU plotting config followed by the recovery override. It also
checks paired caller and REDUX64CPU allocations remain. Target patient recovery
uses the existing launcher --resume --workflow-dir --task-config, preserving
completed cached work and the prior execution/source records.

Primary implementation: https://github.com/hartwigmedical/hmftools/blob/linx-v2.3.1/linx/src/main/java/com/hartwig/hmftools/linx/visualiser/SvVisualiser.java

Real-data rendering verification remains a separate recovery gate. KQ0003's
active frozen execution is not modified by publishing this component.
