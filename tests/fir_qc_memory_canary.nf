nextflow.enable.dsl=2
include { LAB_WGS_METRICS } from '../workflow/laboratory_qc.nf'
params.fixture_manifest=null
workflow QC_CANARY {
    def fixture=new groovy.json.JsonSlurper().parse(file(params.fixture_manifest).toFile())
    def inputs=Channel.fromList(fixture.rows).map { s ->
        tuple('SYNTHETIC',s.id,s.bam_gib,LabQcResources.coverage(s.bam_gib,s.summary),
              file(s.bam),file(s.bai),file(fixture.reference),file(fixture.fai))
    }
    LAB_WGS_METRICS(inputs)
}
workflow { QC_CANARY() }
