nextflow.enable.dsl=2

params.plan = null
params.outdir = null
params.case_id = null
params.existing_predictions = null
params.existing_export = null
params.existing_ch = null

process BLOOD_CH {
    tag "${meta.case_id}"
    cpus { meta.blood_ch.resources.cpus }
    memory { meta.blood_ch.resources.memory_gib.GB }
    time { meta.blood_ch.resources.minutes.min }
    errorStrategy 'finish'
    publishDir "${params.outdir}/${meta.case_id}", mode: 'copy'
    input:
    tuple val(meta), path(plan)
    output:
    tuple val(meta), path('blood_ch'), emit: results
    script:
    """
    python3 '${projectDir}/extension_tasks.py' --plan '${plan}' --case-id '${meta.case_id}' \
      --stage blood_ch --outdir blood_ch --threads ${task.cpus}
    """
    stub:
    """
    mkdir blood_ch
    echo '{"status":"STUB_COMPLETED","synthetic":true}' > blood_ch/status.json
    """
}

process NEO_PREPARE {
    tag "${meta.case_id}"
    cpus { meta.rna_neoantigens.resources.cpus }
    memory { meta.rna_neoantigens.resources.memory_gib.GB }
    time { meta.rna_neoantigens.resources.minutes.min }
    errorStrategy 'finish'
    publishDir "${params.outdir}/${meta.case_id}", mode: 'copy'
    input:
    tuple val(meta), path(plan)
    output:
    tuple val(meta), path('neo_export'), emit: prepared
    script:
    """
    python3 '${projectDir}/extension_tasks.py' --plan '${plan}' --case-id '${meta.case_id}' \
      --stage neo_prepare --outdir neo_export --threads ${task.cpus}
    """
    stub:
    """
    mkdir neo_export
    echo '{"status":"PREPARED","synthetic":true,"resources":{"cpus":1,"memory_gib":1,"minutes":5}}' > neo_export/task_metadata.json
    echo '{"status":"PREPARED","synthetic":true}' > neo_export/status.json
    """
}

process NEO_PREDICT {
    tag "${meta.case_id}"
    cpus { allowance.cpus }
    memory { allowance.memory_gib.GB }
    time { allowance.minutes.min }
    errorStrategy 'finish'
    publishDir "${params.outdir}/${meta.case_id}", mode: 'copy'
    input:
    tuple val(meta), path(prepared), val(allowance), path(plan)
    output:
    tuple val(meta), path('rna_neoantigens'), emit: results
    script:
    """
    python3 '${projectDir}/extension_tasks.py' --plan '${plan}' --case-id '${meta.case_id}' \
      --stage neo_predict --outdir rna_neoantigens --threads ${task.cpus} --prepared '${prepared}'
    """
    stub:
    """
    mkdir rna_neoantigens
    echo '{"status":"STUB_COMPLETED","synthetic":true}' > rna_neoantigens/status.json
    """
}

workflow OPTIONAL_EXTENSIONS {
    if (!params.plan || !params.outdir) error 'Supply --plan and --outdir'
    def planFile = file(params.plan, checkIfExists: true)
    def plan = OptionalMetadata.readJson(planFile)
    def selected = params.case_id ? plan.cases.findAll { it.case_id == params.case_id } : plan.cases
    if (params.case_id && selected.size() != 1) error 'Select exactly one configured case'
    def cases = Channel.fromList(selected)
    BLOOD_CH(cases.filter { it.blood_ch.status == 'READY' }.map { tuple(OptionalMetadata.copyCase(it), planFile) })
    NEO_PREPARE(cases.filter { it.rna_neoantigens.status == 'READY' }.map { tuple(OptionalMetadata.copyCase(it), planFile) })
    def predictions = NEO_PREPARE.out.prepared.map { meta, prepared ->
        def taskMeta = OptionalMetadata.readJson(prepared.resolve('task_metadata.json'))
        tuple(meta, prepared, taskMeta)
    }.filter { meta, prepared, taskMeta -> taskMeta.status == 'PREPARED' }
     .map { meta, prepared, taskMeta -> tuple(OptionalMetadata.copyCase(meta), prepared, OptionalMetadata.copyCase(taskMeta.resources), planFile) }
    NEO_PREDICT(predictions)
}

process NEO_REVIEW {
    tag "${meta.case_id}"
    cpus 2
    memory { (12 + Math.ceil(epitope_gib * 8)).GB }
    time { (30 + Math.ceil(epitope_gib) * 30).min }
    errorStrategy 'finish'
    publishDir "${params.outdir}/${meta.case_id}", mode: 'copy'
    input:
    tuple val(meta), path(prediction, stageAs: 'completed_predictions'), path(prepared, stageAs: 'completed_export'), val(epitope_gib), path(plan)
    output:
    tuple val(meta), path('rna_neoantigens'), emit: results
    script:
    """
    python3 '${projectDir}/extension_tasks.py' --plan '${plan}' --case-id '${meta.case_id}' \
      --stage neo_review --outdir rna_neoantigens --threads ${task.cpus} \
      --prediction '${prediction}' --prepared '${prepared}'
    """
}

workflow REVIEW_EXISTING_NEO {
    if (!params.plan || !params.outdir || !params.case_id || !params.existing_predictions || !params.existing_export)
        error 'Supply --plan, --outdir, --case_id, --existing_predictions and --existing_export'
    def planFile = file(params.plan, checkIfExists: true)
    def plan = OptionalMetadata.readJson(planFile)
    def matches = plan.cases.findAll { it.case_id == params.case_id }
    if (matches.size() != 1) error 'Select exactly one configured case'
    def meta = matches[0]
    def prediction = file(params.existing_predictions, checkIfExists: true)
    def prepared = file(params.existing_export, checkIfExists: true)
    def scores = prediction.resolve("pvacseq/MHC_Class_I/${meta.tumour_sample}.all_epitopes.tsv")
    NEO_REVIEW(Channel.of(tuple(OptionalMetadata.copyCase(meta), prediction, prepared, scores.size() / (1024d*1024d*1024d), planFile)))
}

// Recovery deliberately has no BLOOD_CH or NEO_PREPARE invocation. Completed
// native/CH outputs and the existing export are read-only prerequisites.
workflow PREDICT_EXISTING_NEO {
    if (!params.plan || !params.outdir || !params.case_id || !params.existing_export)
        error 'Supply --plan, --outdir, --case_id and --existing_export'
    def planFile = file(params.plan, checkIfExists: true)
    def plan = OptionalMetadata.readJson(planFile)
    def matches = plan.cases.findAll { it.case_id == params.case_id }
    if (matches.size() != 1) error 'Select exactly one configured case'
    def meta = matches[0]
    if (meta.rna_neoantigens.status != 'READY') error 'RNA neoantigens are not ready in the bound plan'
    def prepared = file(params.existing_export, checkIfExists: true)
    def taskMeta = OptionalMetadata.readJson(prepared.resolve('task_metadata.json'))
    if (taskMeta.status != 'PREPARED') error 'Supply a successfully prepared export'
    NEO_PREDICT(Channel.of(tuple(OptionalMetadata.copyCase(meta), prepared, OptionalMetadata.copyCase(taskMeta.resources), planFile)))
}

// Rebuild derivative export from completed native small products only. Does
// not invoke BLOOD_CH, NEO_PREDICT or any native process.
workflow PREPARE_EXISTING_NEO {
    if (!params.plan || !params.outdir || !params.case_id)
        error 'Supply --plan, --outdir and --case_id'
    def planFile = file(params.plan, checkIfExists: true)
    def plan = OptionalMetadata.readJson(planFile)
    def matches = plan.cases.findAll { it.case_id == params.case_id }
    if (matches.size() != 1) error 'Select exactly one configured case'
    if (matches[0].rna_neoantigens.status != 'READY') error 'RNA neoantigens are not ready in the bound plan'
    NEO_PREPARE(Channel.of(tuple(OptionalMetadata.copyCase(matches[0]), planFile)))
}

// Review-only recovery stages only these small CH products, never BAM links.
process BLOOD_CH_REVIEW {
    tag "${meta.case_id}"
    cpus 2
    memory 4.GB
    time 30.min
    errorStrategy 'finish'
    publishDir "${params.outdir}/${meta.case_id}", mode: 'copy'
    input:
    tuple val(meta), path(ch_files, stageAs: 'completed_ch/*'), path(purity), path(plan)
    output:
    tuple val(meta), path('blood_ch'), emit: results
    script:
    """
    python3 '${projectDir}/ch_review_recovery.py' run --plan '${plan}' \
      --source completed_ch --purity '${purity}' --outdir blood_ch
    """
}

workflow REVIEW_EXISTING_CH {
    if (!params.plan || !params.outdir || !params.case_id || !params.existing_ch)
        error 'Supply --plan, --outdir, --case_id and --existing_ch'
    def planFile = file(params.plan, checkIfExists: true)
    def plan = OptionalMetadata.readJson(planFile)
    def matches = plan.cases.findAll { it.case_id == params.case_id }
    if (matches.size() != 1) error 'Select exactly one configured CH case'
    def meta = matches[0]
    def source = file(params.existing_ch, checkIfExists: true)
    def names = ['source_plan.json', 'status.json', 'commands.json',
                 "${meta.case_id}.chip_variants.tsv", "${meta.case_id}.chip_summary.json"]
    def inputs = names.collect { source.resolve(it) }
    def vcf = source.resolve("pave/${meta.case_id}.chip.annotated.vcf.gz")
    inputs.add(vcf)
    def index = source.resolve("pave/${meta.case_id}.chip.annotated.vcf.gz.tbi")
    if (index.exists()) inputs.add(index)
    if (inputs.any { !it.isFile() }) error 'Required completed CH inputs are missing'
    def purity = file("${meta.results_case_dir}/purple/${meta.tumour_sample}.purple.purity.tsv", checkIfExists: true)
    BLOOD_CH_REVIEW(Channel.value(tuple(OptionalMetadata.copyCase(meta), inputs, purity, planFile)))
}
