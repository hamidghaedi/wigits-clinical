nextflow.enable.dsl = 2
process ESVEE {
    executor 'local'
    cpus 1
    memory '2 GB'
    time '5min'
    publishDir params.outdir, mode: 'copy'
    output:
    path 'versions.txt'
    script:
    '''
    esvee -Xmx1g -version > versions.txt 2>&1
    java --version >> versions.txt 2>&1
    grep -q 'Esvee version 2.0.1' versions.txt
    grep -q '17.0.21' versions.txt
    '''
}
workflow ESVEE_CALLING { ESVEE() }
workflow WGTS { ESVEE_CALLING() }
workflow { WGTS() }
