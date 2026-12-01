// Runner copies the pinned upstream module byte-for-byte beside this fixture.
include { SAMTOOLS_SORT } from './native_sort/main'

process DNA_DONE {
    output:
    path 'dna.done'
    script:
    """
    echo 'unrelated completed DNA fixture' > dna.done
    """
}
workflow READ_ALIGNMENT_RNA {
    SAMTOOLS_SORT(channel.of(tuple([id:'test',prefix:'sorted_test'],file(params.bam))))
}
workflow WGTS {
    DNA_DONE()
    READ_ALIGNMENT_RNA()
}
workflow { WGTS() }
