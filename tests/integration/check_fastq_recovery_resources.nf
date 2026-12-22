nextflow.enable.dsl = 2
params.workflow_dir = null
params.out = null
workflow {
    def policy = new GroovyClassLoader(this.class.classLoader).parseClass(
        new File(params.workflow_dir + '/lib/FastqRecoveryResources.groovy'))
    def gib = 1024L * 1024L * 1024L
    assert policy.allowance(1L).memory_gb == 32
    assert policy.allowance(180L * gib).memory_gb == 64
    assert policy.allowance(180L * gib).hours == 18
    assert policy.allowance(193333859887L).memory_gb == 64
    assert policy.allowance(1024L * gib).memory_gb == 128
    def explicit = policy.allowance(180L * gib,
        [recovery_cpus: 4, recovery_memory_gb: 2, recovery_hours: 1])
    assert explicit.cpus == 4 && explicit.memory_gb == 2 && explicit.hours == 1
    boolean refused = false
    try { policy.allowance(1L, [recovery_cpus: 1]) } catch (IllegalArgumentException e) { refused = true }
    assert refused
    new File(params.out).text = groovy.json.JsonOutput.toJson(
        [status:'PASS', input_193333859887_bytes:policy.allowance(193333859887L), overrides:explicit]) + '\n'
}
