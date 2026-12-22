nextflow.enable.dsl = 2

include { LAB_FASTQ_QC as RNA_FASTP } from './laboratory_qc'

params.manifest = null
params.outdir = null
params.release_commit = null
params.fastp_image = null
params.multiqc_image = null
params.rseqc_image = null

process RNA_RSEQC {
    tag "$sample:$module"
    container params.rseqc_image
    cpus 1
    memory { allowance.memory_gib.GB }
    time { allowance.minutes.min }
    input:
    tuple val(run), val(sample), val(module), val(allowance), path(bam), path(bai)
    path bed
    path helper
    output:
    tuple val(run), path('rseqc/*'), emit: files
    script:
    """
    env -u PYTHONPATH -u PYTHONHOME PYTHONNOUSERSITE=1 python3 -I ${helper} \
      --module '${module}' --bam ${bam} --bed ${bed} --sample '${sample}' --out rseqc
    """
}

process RNA_SAVED {
    executor 'local'
    cpus 1
    memory '512 MB'
    input:
    tuple val(run), val(sources)
    output:
    tuple val(run), path('saved/*'), emit: files
    script:
    def quote = { v -> "'" + v.toString().replace("'", "'\\''") + "'" }
    'mkdir -p saved\n' + sources.collect { name, source ->
        "cp -rL -- ${quote(source)} ${quote('saved/'+name)}"
    }.join('\n')
}

process RNA_REPORT {
    tag "$run"
    container params.multiqc_image
    cpus 1
    memory '6 GB'
    time '1h'
    publishDir "${params.outdir}/${run}", mode: 'copy'
    input:
    tuple val(run), path(metrics, stageAs: 'metrics/*')
    path manifest
    path logo
    path css
    path helper
    path date_helper
    output:
    path '*.multiqc_report.html'
    path '*_data.zip'
    path 'qc'
    path 'provenance'
    path '_SUCCESS'
    script:
    """
    python3 ${helper} prepare --manifest ${manifest} --run '${run}' --metrics metrics --logo ${logo} --css ${css} --commit '${params.release_commit}'
    multiqc qc --config multiqc_config.json --force --zip-data-dir --filename '${run}.multiqc_report.html' --outdir .
    python3 ${helper} finalize --manifest ${manifest} --run '${run}' --commit '${params.release_commit}'
    """
}

workflow LAB_RNA_QC {
    def m = new groovy.json.JsonSlurper().parse(file(params.manifest).toFile())
    def samples = m.samples
    if (!samples || !params.release_commit) error 'RNA manifest and pinned release commit are required'
    samples.groupBy { it.run_id }.each { run, group ->
        if (group.collect { it.sample_id }.sort() != m.expected_samples[run]?.sort()) error "RNA membership differs: $run"
    }
    def sizes = samples.groupBy { it.run_id }.collectEntries { run, group ->
        [(run): group.sum { s -> s.reuse_files ? 1 : (s.fastqs.size() + (s.rseqc_to_run ?: []).size() + 1) }]
    }
    ch = Channel.fromList(samples)
    raw = ch.filter { !it.reuse_files }.flatMap { s -> s.fastqs.collect { q ->
        tuple(s.run_id, s.sample_id, q.label, q.input_gib, file(q.r1, checkIfExists:true), file(q.r2, checkIfExists:true))
    } }
    saved = ch.map { s -> tuple(s.run_id, s.reuse_files ?: s.saved_files) }
    rseqc = ch.filter { !it.reuse_files }.flatMap { s ->
        (s.rseqc_to_run ?: []).collect { module ->
            tuple(s.run_id,s.sample_id,module,s.rseqc_allowances[module],file(s.bam,checkIfExists:true),file(s.bai,checkIfExists:true))
        }
    }
    RNA_FASTP(raw)
    if (samples.any { (it.rseqc_to_run ?: []).size() > 0 }) {
        RNA_RSEQC(rseqc,file(m.annotation_bed,checkIfExists:true),file("${projectDir}/rseqc_qc.py"))
    }
    RNA_SAVED(saved)
    rseqc_files = samples.any { (it.rseqc_to_run ?: []).size() > 0 } ? RNA_RSEQC.out.files : Channel.empty()
    all = RNA_FASTP.out.files.mix(RNA_SAVED.out.files).mix(rseqc_files)
        .map { row -> tuple(groupKey(row[0],sizes[row[0]]),row[1..-1]) }.groupTuple()
        .map { key, groups -> tuple(key.groupTarget,groups.flatten()) }
    RNA_REPORT(all,file(params.manifest),file(m.logo),file(m.css),file("${projectDir}/rna_laboratory_qc.py"),file("${projectDir}/report_dates.py"))
}
