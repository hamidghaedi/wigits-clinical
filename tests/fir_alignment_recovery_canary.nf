nextflow.enable.dsl=2
params.inputs = null
params.markers = null
params.add_retry = false

process BWAMEM2_ALIGN {
    tag "${meta.id}"
    input:
    tuple val(meta), path(reads_fwd), path(reads_rev)
    output:
    path 'done.txt'
    script:
    """
    if [ '${meta.id}' = RETRY ] && [ ! -f '${params.markers}/dna' ]; then
        touch '${params.markers}/dna'
        exit 140
    fi
    printf '%s\\n' '${meta.id}' > done.txt
    """
}

process STAR_ALIGN {
    tag "${meta.id}"
    input:
    tuple val(meta), path(reads_fwds), path(reads_revs)
    output:
    path 'done.txt'
    script:
    """
    if [ '${meta.id}' = RETRY ] && [ ! -f '${params.markers}/rna' ]; then
        touch '${params.markers}/rna'
        exit 140
    fi
    printf '%s\\n' '${meta.id}' > done.txt
    """
}

process SAGE_SOMATIC {
    tag "${meta.id}"
    input:
    tuple val(meta), path(native_vcf)
    output:
    path 'done.txt'
    script:
    """
    cat '${native_vcf}' > done.txt
    printf '%s\\n' '${meta.id}' >> done.txt
    """
}

workflow READ_ALIGNMENT_DNA {
    take: inputs
    main: BWAMEM2_ALIGN(inputs)
}
workflow READ_ALIGNMENT_RNA {
    take: inputs
    main: STAR_ALIGN(inputs)
}
workflow WGTS {
    ids = params.add_retry ? ['GOOD','RETRY'] : ['GOOD']
    dna = Channel.fromList(ids).map { id -> tuple([id:id], file("${params.inputs}/dna.R1"), file("${params.inputs}/dna.R2")) }
    rna = Channel.fromList(ids).map { id -> tuple([id:id], [file("${params.inputs}/rna.R1")], [file("${params.inputs}/rna.R2")]) }
    READ_ALIGNMENT_DNA(dna)
    READ_ALIGNMENT_RNA(rna)
    SAGE_SOMATIC(Channel.of(tuple([id:'unchanged-native-science'], file("${params.inputs}/native.vcf"))))
}

workflow NFCORE_ONCOANALYSER {
    WGTS()
}

workflow {
    NFCORE_ONCOANALYSER()
}
