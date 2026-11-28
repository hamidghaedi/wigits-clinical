nextflow.enable.dsl = 2

include { LAB_FASTQ_QC as RNA_FASTP } from './laboratory_qc'

params.manifest = null
params.outdir = null
params.release_commit = null
params.fastp_image = null
params.falco_image = null
params.rseqc_image = null
params.samtools_image = null
params.multiqc_image = null

process RNA_FALCO {
    tag "$sample:$lane"
    container params.falco_image
    cpus 2
    memory '6 GB'
    time { Math.max(60, Math.ceil(gib * 3)) * 1.min }
    input:
    tuple val(run), val(sample), val(lane), val(gib), path(r1), path(r2)
    output:
    tuple val(run), path('falco/*'), emit: files
    script:
    """
    mkdir -p falco/${sample}_${lane}_R1_fastqc falco/${sample}_${lane}_R2_fastqc
    falco --version > falco/${sample}_${lane}.falco.version.txt 2>&1
    falco -S -o falco/${sample}_${lane}_R1_fastqc ${r1} & p1=\$!
    falco -S -o falco/${sample}_${lane}_R2_fastqc ${r2} & p2=\$!
    result=0
    wait \$p1 || result=1
    wait \$p2 || result=1
    exit \$result
    """
}

process RNA_FLAGSTAT {
    tag "$sample"
    container params.samtools_image
    cpus 4
    memory '6 GB'
    time { Math.max(60, Math.ceil(gib * 2)) * 1.min }
    input:
    tuple val(run), val(sample), val(gib), path(bam), path(bai)
    output:
    tuple val(run), path("${sample}.flagstat.txt"), path("${sample}.samtools.version.txt"), emit: files
    script:
    """
    samtools --version > ${sample}.samtools.version.txt
    samtools flagstat -@ ${task.cpus} ${bam} > ${sample}.flagstat.txt
    """
}

process RNA_RSEQC {
    tag "$sample"
    container params.rseqc_image
    cpus 1
    memory '16 GB'
    time { Math.max(60, Math.ceil(gib * 3)) * 1.min }
    input:
    tuple val(run), val(sample), val(gib), path(bam), path(bai)
    path bed
    output:
    tuple val(run), path("${sample}.read_distribution.txt"), path("${sample}.infer_experiment.txt"), path("${sample}.rseqc.version.txt"), emit: files
    script:
    """
    read_distribution.py --version > ${sample}.rseqc.version.txt 2>&1
    read_distribution.py -i ${bam} -r ${bed} > ${sample}.read_distribution.txt
    infer_experiment.py -i ${bam} -r ${bed} > ${sample}.infer_experiment.txt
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
        [(run): group.sum { s -> s.reuse_files ? 1 : (s.fastqs.size()*2 + 3) }]
    }
    ch = Channel.fromList(samples)
    raw = ch.filter { !it.reuse_files }.flatMap { s -> s.fastqs.collect { q ->
        tuple(s.run_id, s.sample_id, q.label, q.input_gib, file(q.r1, checkIfExists:true), file(q.r2, checkIfExists:true))
    } }
    bam = ch.filter { !it.reuse_files }.map { s -> tuple(s.run_id, s.sample_id, s.bam_gib, file(s.bam, checkIfExists:true), file(s.bai, checkIfExists:true)) }
    saved = ch.map { s -> tuple(s.run_id, s.reuse_files ?: s.saved_files) }
    RNA_FASTP(raw)
    RNA_FALCO(raw)
    RNA_FLAGSTAT(bam)
    RNA_RSEQC(bam, file(m.annotation_bed))
    RNA_SAVED(saved)
    all = RNA_FASTP.out.files.mix(RNA_FALCO.out.files).mix(RNA_FLAGSTAT.out.files).mix(RNA_RSEQC.out.files).mix(RNA_SAVED.out.files)
        .map { row -> tuple(groupKey(row[0],sizes[row[0]]),row[1..-1]) }.groupTuple()
        .map { key, groups -> tuple(key.groupTarget,groups.flatten()) }
    RNA_REPORT(all,file(params.manifest),file(m.logo),file(m.css),file("${projectDir}/rna_laboratory_qc.py"))
}
