nextflow.enable.dsl = 2

params.bam = null
params.sample = null
params.outdir = null
params.python = 'python3'
params.recovery_cpus = 16
params.recovery_memory_gb = null
params.recovery_hours = null

process RECOVER_FASTQS {
    tag params.sample
    cpus { FastqRecoveryResources.allowance(bam.size(), params).cpus }
    memory { FastqRecoveryResources.allowance(bam.size(), params).memory_gb.GB }
    time { FastqRecoveryResources.allowance(bam.size(), params).hours.h }
    errorStrategy 'terminate'
    publishDir params.outdir, mode: 'copy', overwrite: false, saveAs: { name -> name.tokenize('/').last() }

    input:
    path bam

    output:
    path 'recovered/*', emit: files

    script:
    def allocation = groovy.json.JsonOutput.toJson(FastqRecoveryResources.allowance(bam.size(), params))
    """
    ${params.python} ${projectDir}/prepare_full_fastqs.py \
        --bam '${bam}' --sample '${params.sample}' --outdir recovered \
        --threads ${task.cpus} --verification basic
    printf '%s\\n' '${allocation}' > recovered/resource_allocation.json
    """
}

workflow {
    if (!params.bam || !params.sample || !params.outdir) error 'Supply --bam, --sample and --outdir'
    if (!(params.sample ==~ /[A-Za-z0-9][A-Za-z0-9_.-]*/)) error 'Expected a literal sample identifier'
    RECOVER_FASTQS(channel.value(file(params.bam, checkIfExists: true)))
}
