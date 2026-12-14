// Metadata-only fixture: the resource values below are observed, never consumed.
process REDUX {
    errorStrategy 'retry'
    maxRetries 1
    input:
    val meta
    output:
    path "${meta.sample_id}.allocation.tsv"
    script:
    """
    printf '%s\\t%s\\t%s\\t%s\\n' '${task.attempt}' '${task.time.toHours()}' '${task.cpus}' '${task.memory.toGiga()}' > ${meta.sample_id}.allocation.tsv
    [[ '${params.mode}' != retry || '${task.attempt}' != 1 ]]
    """
}
process SAGE_SOMATIC {
    errorStrategy 'retry'
    maxRetries 1
    input:
    val meta
    output:
    path "${meta.sample_id}.allocation.tsv"
    script:
    """
    printf '%s\\t%s\\t%s\\t%s\\n' '${task.attempt}' '${task.time.toHours()}' '${task.cpus}' '${task.memory.toGiga()}' > ${meta.sample_id}.allocation.tsv
    [[ '${params.mode}' != retry || '${task.attempt}' != 1 ]]
    """
}
process COMPLETED_WORK {
    input:
    val x
    output:
    path 'complete.txt'
    script:
    """
    echo '$x' > complete.txt
    """
}
workflow {
    REDUX(channel.value([sample_id:'tumor']))
    SAGE_SOMATIC(channel.value([sample_id:'pair']))
    COMPLETED_WORK(channel.value('preserved'))
}
