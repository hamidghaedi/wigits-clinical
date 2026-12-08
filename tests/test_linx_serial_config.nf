nextflow.enable.dsl = 2
process LINX_VISUALISER {
    executor 'local'
    cpus 64
    memory '1 GB'
    time '1min'
    publishDir params.outdir, mode: 'copy'
    output:
    path 'resources.txt'
    script:
    "test ${task.cpus} -eq 1; printf '%s\\n' '${task.cpus}' > resources.txt"
}
workflow LINX_PLOTTING { LINX_VISUALISER() }
workflow WGTS { LINX_PLOTTING() }
workflow NFCORE_ONCOANALYSER { WGTS() }
workflow { NFCORE_ONCOANALYSER() }
