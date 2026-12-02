nextflow.enable.dsl=2
params.plan = null
workflow {
    def plan = OptionalMetadata.readJson(file(params.plan, checkIfExists: true))
    def checkPlain
    checkPlain = { value ->
        assert !value.getClass().getName().contains('LazyMap')
        if (value instanceof Map) value.values().findAll { it != null }.each { checkPlain(it) }
        if (value instanceof List) value.findAll { it != null }.each { checkPlain(it) }
    }
    checkPlain(plan)
    assert plan.cases.size() > 0
    def original = plan.cases[0]
    def first = OptionalMetadata.copyCase(original)
    def second = OptionalMetadata.copyCase(original)
    assert first == original && second == original
    assert !first.is(second) && !first.options.is(second.options)
    def originalCpu = original.blood_ch.resources.cpus
    first.blood_ch.resources.cpus = 909
    assert second.blood_ch.resources.cpus == originalCpu
    assert original.blood_ch.resources.cpus == originalCpu
    assert OptionalMetadata.copyCase([empty:[:], list:[[flag:true,n:null,number:0.125]]]) == [empty:[:], list:[[flag:true,n:null,number:0.125]]]
    println 'PASS eager nested JSON; branch-private mutable objects; values preserved'
}
