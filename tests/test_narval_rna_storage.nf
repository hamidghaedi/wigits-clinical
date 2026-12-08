nextflow.enable.dsl = 2
include { SAMTOOLS_SORT } from './native_sort/main'
process MAKE_FIXTURE {
    container params.samtools_image
    output:
    path 'region.sorted.bam'
    script:
    '''
    awk 'BEGIN { print "@HD\\tVN:1.6\\tSO:unsorted"; print "@SQ\\tSN:chr1\\tLN:10000000"; for(i=100000;i>0;i--) printf "read%06d\\t0\\tchr1\\t%d\\t60\\t50M\\t*\\t0\\t0\\tAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\\tIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIII\\n", i,i*10 }' > reads.sam
    samtools view -b reads.sam > region.sorted.bam
    '''
}
process DNA_DONE {
    output:
    path 'dna.done'
    script:
    'echo cached > dna.done'
}
workflow READ_ALIGNMENT_RNA {
    take:
    fixture
    main:
    SAMTOOLS_SORT(fixture.map { tuple([id:'test',prefix:'sorted_test'],it) })
}
workflow WGTS {
    DNA_DONE()
    MAKE_FIXTURE()
    READ_ALIGNMENT_RNA(MAKE_FIXTURE.out)
}
workflow { WGTS() }
