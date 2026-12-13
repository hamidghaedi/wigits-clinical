// Metadata-only retry fixture; sparse BAM is sized, never read as sequence.
process SAMTOOLS_SORT {
    input:
    tuple val(meta), path(bam)
    output:
    path 'allocation.tsv'
    errorStrategy 'retry'
    maxRetries 1
    script:
    """
    printf '%s\\t%s\\t%s\\t%s\\n' '${task.attempt}' '${task.time.toHours()}' '${task.cpus}' '${task.memory.toGiga()}' > allocation.tsv
    if [[ '${params.mode}' == retry && '${task.attempt}' == 1 ]] || \
       [[ '${params.mode}' == resume && '${task.time.toHours()}' -lt 24 ]]; then
        cat allocation.tsv >&2
        exit 140
    fi
    """
}
workflow READ_ALIGNMENT_RNA {
    SAMTOOLS_SORT(channel.value(tuple([id:'retry'], file(params.input))))
}
workflow WGTS { READ_ALIGNMENT_RNA() }
workflow { WGTS() }
