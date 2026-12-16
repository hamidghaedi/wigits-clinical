/** BAM-read recovery only; no native analysis allocation is changed. */
class FastqRecoveryResources {
    static Map allowance(long bytes, Map options = [:]) {
        if (bytes < 0) throw new IllegalArgumentException('Negative input bytes')
        double gib = bytes / (1024d * 1024d * 1024d)
        int cpus = (options.recovery_cpus ?: 16) as int
        int memory = options.recovery_memory_gb != null ? options.recovery_memory_gb as int :
            Math.min(128, Math.max(32, 32 * (Math.ceil(gib / 128d) as int)))
        int hours = options.recovery_hours != null ? options.recovery_hours as int :
            Math.min(72, Math.max(12, (Math.ceil(gib / 16d) as int) + 6))
        if (cpus < 4 || memory < 1 || hours < 1)
            throw new IllegalArgumentException('Recovery requires >=4 CPUs and positive memory/hours')
        [cpus: cpus, memory_gb: memory, hours: hours, input_bytes: bytes,
         policy: 'bam-recovery-input-v1']
    }
}
