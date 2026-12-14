nextflow.enable.dsl = 2

params.bam = null
params.sample = null
params.outdir = null
params.python = 'python3'

process RECOVER_FASTQS {
    tag params.sample
    cpus 8
    memory '16 GB'
    time '12h'
    errorStrategy 'terminate'
    publishDir params.outdir, mode: 'copy', overwrite: false, saveAs: { name -> name.tokenize('/').last() }

    input:
    path bam

    output:
    path 'recovered/*', emit: files

    script:
    """
    ${params.python} ${projectDir}/prepare_full_fastqs.py \
        --bam '${bam}' --sample '${params.sample}' --outdir recovered \
        --threads ${task.cpus} --verification basic
    """
}

workflow {
    if (!params.bam || !params.sample || !params.outdir) error 'Supply --bam, --sample and --outdir'
    if (!(params.sample ==~ /[A-Za-z0-9][A-Za-z0-9_.-]*/)) error 'Expected a literal sample identifier'
    RECOVER_FASTQS(channel.value(file(params.bam, checkIfExists: true)))
}
