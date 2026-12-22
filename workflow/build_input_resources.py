#!/usr/bin/env python3
"""Generate initial site resources from measured existing inputs or recovery records.

Policy input-v5: BWA-MEM2 keeps64CPUs fixed; RAM and walltime use
each task's actual FASTQ pair and documented observed allowances. REDUX uses its
own complete sample. Paired callers retain their combined workload sizing.
For sample/case steps, units = ceil(primary reads / 250 million), or compressed
input GiB / 10 when a verified read count is unavailable. Heavy threaded
processes use 64 CPUs above 250 million input reads, otherwise 16.
Memory and walltime increase with stage-relevant units, with explicit
floors. This is conservative first-full-case extrapolation, not a fitted or
universally runtime-validated performance model. Native scientific code and
arguments remain unchanged. Fir can select a prospective time-only envelope
with a bounded allowance on the existing retry.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path


POLICY = 'input-v6'

# Fir-only prospective walltime envelopes. Workload units keep the existing
# sample/pair compressed-byte or measured-read basis; CPU/RAM are untouched.
# Hours are conservative allowances, not fitted runtime predictions.
FIR_WALLTIMES = {
    'SAGE_SOMATIC': (4, 0.15), 'SAGE_GERMLINE': (2, 0.12),
    'ESVEE': (4, 0.20), 'VIRUSBREAKEND': (16, 0.40),
    'AMBER': (2, 0.06), 'COBALT': (2, 0.08),
    'BAMTOOLS': (2, 0.08), 'CIDER': (2, 0.08),
    'LILAC': (2, 0.06), 'PURPLE': (2, 0.06),
    'SAGE_APPEND.*': (2, 0.08), 'LINX_VISUALISER': (2, 0.08),
    'REDUX': (4, 0.20),
}
FIR_WALLTIME_POLICY = 'fir-measured-v1'


def fir_walltime(stage, workload_units, attempt=1):
    if stage not in FIR_WALLTIMES or workload_units < 1 or attempt not in (1,2):
        raise ValueError('Fir walltime requires a known stage, positive workload and attempt1/2')
    floor, rate = FIR_WALLTIMES[stage]
    initial = math.ceil(max(floor,rate*workload_units))
    request = math.ceil(initial*(1 if attempt==1 else 1.5))
    if request > 168:
        raise ValueError('Fir walltime exceeds reviewed seven-day envelope')
    return request


def apply_fir_walltimes(resources, redux):
    for name, value in resources.items():
        if name in FIR_WALLTIMES and not value.get('dynamic'):
            value['time_hours'] = fir_walltime(name,value['workload_units'])
    for value in redux.values():
        value['time_hours'] = fir_walltime('REDUX',value['workload_units'])


def fir_time_closure(hours):
    return ("{ if (!(task.attempt in [1,2])) throw new IllegalArgumentException('Fir supports the existing one retry only'); "
            f"def request = Math.ceil({hours}d * (task.attempt == 1 ? 1d : 1.5d)).toLong(); "
            "if (request > 168) throw new IllegalArgumentException('Fir time exceeds reviewed limit'); request.h }")


# Conservative envelopes from completed native RNA tasks; see RNA_RESOURCE_SIZING.md.
# Size is a workload proxy, not a read count or prediction of duplicate complexity.
RNA_RESOURCES = {
    'STAR_ALIGN': dict(cpus=64, basis='all_task_FASTQ_bytes', memory_floor=96,
        memory_base=96, memory_per_gib=0.5, time_floor=2, hours_per_gib=0.042,
        time_multiplier=2, additional_hours=0.5, time_round_hours=1),
    'SAMTOOLS_SORT': dict(cpus=64, basis='task_unsorted_BAM_bytes', memory_floor=80,
        memory_base=48, memory_per_gib=0.0625, time_floor=8, hours_per_gib=0.004,
        time_multiplier=2, additional_hours=2, time_round_hours=2),
    'GATK4_MARKDUPLICATES': dict(cpus=8, basis='all_task_sorted_BAM_bytes', memory_floor=128,
        memory_base=96, memory_per_gib=0.125, time_floor=12, hours_per_gib=0.060,
        time_multiplier=2, additional_hours=1, time_round_hours=2),
    'ISOFOX': dict(cpus=64, basis='task_duplicate_marked_BAM_bytes', memory_floor=160,
        memory_base=96, memory_per_gib=0.25, time_floor=2, hours_per_gib=0.003,
        time_multiplier=2, additional_hours=0.5, time_round_hours=1),
}


def rna_allocation(stage, input_bytes):
    """Preview the task-local RNA request without reading any payload contents."""
    if input_bytes <= 0:
        raise ValueError('RNA sizing requires a positive task input size')
    spec = RNA_RESOURCES[stage]
    gib = input_bytes / 1024**3
    memory = 16 * math.ceil(max(spec['memory_floor'], spec['memory_base'] + spec['memory_per_gib'] * gib) / 16)
    rounding = spec['time_round_hours']
    hours = rounding * math.ceil(max(spec['time_floor'], spec['time_multiplier'] * spec['hours_per_gib'] * gib + spec['additional_hours']) / rounding)
    if memory > 768 or hours > 336:
        raise ValueError('RNA workload exceeds the eligible resource envelope')
    result=dict(cpus=spec['cpus'], memory_gb=memory, time_hours=hours,
                input_bytes=input_bytes, workload_basis=spec['basis'])
    if stage=='SAMTOOLS_SORT':
        result.update(sort_mib_per_thread=math.floor(memory*1024*0.70/spec['cpus']),local_disk_gib=math.ceil(0.30*gib+16))
    return result


NARVAL_RNA_SORT_TIME_POLICY = 'narval-rna-sort-time-v1'


def narval_rna_sort_time(input_bytes, attempt=1):
    """Conservative Narval I/O envelope, not a fitted runtime prediction.

    Two 808-GiB local-spill sorts exhausted 10h; shared-final I/O remains
    variable. Keep allocation independent of the generic CPU/RAM policy.
    """
    if input_bytes <= 0 or attempt not in (1, 2):
        raise ValueError('Narval sort sizing requires positive bytes and attempt 1 or 2')
    gib = input_bytes / 1024**3
    base = 2 * math.ceil(max(24, 0.012 * gib + 4) / 2)
    hours = 2 * math.ceil(base * (1 if attempt == 1 else 1.5) / 2)
    if hours > 72:
        raise ValueError('Narval RNA sort exceeds the reviewed 72-hour walltime envelope')
    return dict(policy=NARVAL_RNA_SORT_TIME_POLICY, time_hours=hours,
                input_bytes=input_bytes, attempt=attempt,
                workload_basis='task_unsorted_BAM_bytes')


def render_rna_config(stages=None):
    """Native module names/variables; evaluate sizes after preceding tools finish."""
    inputs = {
        'STAR_ALIGN': '[reads_fwds, reads_revs].flatten()',
        'SAMTOOLS_SORT': '(bam instanceof Collection ? bam : [bam])',
        'GATK4_MARKDUPLICATES': '(bam instanceof Collection ? bam : [bam])',
        'ISOFOX': '(aln instanceof Collection ? aln : [aln])',
    }
    lines = ['// RNA input-v6: task-local sizes; input-sized sort buffers and I/O allowance.', 'process {']
    for stage, spec in RNA_RESOURCES.items():
        if stages is not None and stage not in stages:continue
        scope = 'ISOFOX_QUANTIFICATION' if stage == 'ISOFOX' else 'READ_ALIGNMENT_RNA'
        lines.extend([f"    withName: '.*:{scope}:{stage}' {{", f"        cpus = {spec['cpus']}"])
        size = f"def gib = {inputs[stage]}.collect {{ it.size() as double }}.sum() / 1073741824.0; "
        memory = f"(16 * Math.ceil(Math.max({spec['memory_floor']}, {spec['memory_base']} + {spec['memory_per_gib']} * gib) / 16)).toLong()"
        hours = f"({spec['time_round_hours']} * Math.ceil(Math.max({spec['time_floor']}, {spec['time_multiplier']} * {spec['hours_per_gib']} * gib + {spec['additional_hours']}) / {spec['time_round_hours']})).toLong()"
        for directive, expression, ceiling, unit in [('memory', memory, 768, 'GB'), ('time', hours, 336, 'h')]:
            lines.append(f"        {directive} = {{ {size}def request = {expression}; "
                         f"if (request > {ceiling}) throw new IllegalArgumentException('RNA {directive} exceeds eligible limit'); request.{unit} }}")
        if stage=='SAMTOOLS_SORT':
            lines.append('        ext.args = { "-m ${Math.floor(task.memory.toBytes() * 0.70d / 1048576d / task.cpus).toLong()}M" }')
        lines.append('    }')
    return '\n'.join(lines + ['}']) + '\n'


def alignment_allocation(input_bytes):
    """Lane preview matching conf/lane_alignment_resources.config exactly.

    Keep64CPUs fixed. Recent 64CPU normal lanes sustained4.27–4.59M pairs/min,
    with up to45.71GiB batch RSS. Estimate pairs at120compressed bytes/pair
    (observed normal range142.96–148.15), allow4M pairs/min with2x time margin
    plus15minutes, round up to hours, minimum1hour. Memory48+2*compressed GiB,
    rounded up to16GiB, retains extra room for larger tumour inputs; historical
    ~67GiB tumour lanes reached144.52GiB RSS. These are conservative allowances,
    not fitted predictions, measured tumour counts or validated minimum RAM.
    """
    gib = input_bytes / 1024**3
    cpus = 64
    memory = 16 * math.ceil((48 + 2 * gib) / 16)
    estimated_pairs = input_bytes / 120
    hours = math.ceil(max(60, 2 * estimated_pairs / 4_000_000 + 15) / 60)
    if memory > 768 or hours > 336:
        raise ValueError('Lane exceeds input-v4 eligible resource envelope')
    return dict(cpus=cpus, memory_gb=memory, time_hours=hours, input_bytes=input_bytes,
                workload_basis='task_FASTQ_pair_compressed_bytes',
                estimated_read_pairs=estimated_pairs, read_pairs_are_estimated=True,
                assumed_compressed_bytes_per_pair=120, pairs_per_minute_allowance=4_000_000,
                time_safety_multiplier=2, additional_minutes=15)


def units(rows):
    return max(1, math.ceil(sum(
        2 * r['read_pairs'] / 250_000_000 if r.get('read_pairs') is not None
        else r['input_bytes'] / (10 * 1024**3) for r in rows)))


def allocation(units, floor_hours, hours_per_unit, base_gb, gb_per_unit, threaded=True):
    cpus = (64 if units >= 2 else 16) if threaded else 8
    hours = int(math.ceil(max(floor_hours, hours_per_unit * units) / 4) * 4)
    memory = int(math.ceil((base_gb + gb_per_unit * units + cpus) / 16) * 16)
    if hours > 336 or memory > 768:
        raise ValueError('Workload exceeds input-v2 eligible resource envelope; issue a reviewed plan')
    return dict(cpus=cpus, memory_gb=memory, time_hours=hours, workload_units=units)


def plan(libraries):
    dna = [r for r in libraries if r['role'] in ('tumor', 'normal')]
    tumor = [r for r in dna if r['role'] == 'tumor']
    normal = [r for r in dna if r['role'] == 'normal']
    rna = [r for r in libraries if r['role'] == 'rna']
    if len(tumor) != 1 or len(normal) != 1 or len(rna) > 1:
        raise ValueError('input-v2 expects one tumour/normal DNA pair and optional tumour RNA')
    d, t, n = units(dna), units(tumor), units(normal)
    r = units(rna)
    largest = max(units([x]) for x in libraries)
    specs = {
        'SAGE_SOMATIC': (d, 24, 1.5, 96, 4),
        'SAGE_GERMLINE': (n, 16, 1.5, 96, 4),
        'ESVEE': (d, 48, 2, 128, 6),
        'AMBER': (d, 8, 0.5, 64, 2),
        'COBALT': (d, 8, 0.5, 64, 2),
        'VIRUSBREAKEND': (t, 24, 2, 96, 4),
        'BAMTOOLS': (largest, 8, 0.5, 32, 1.5),
        'CIDER': (largest, 12, 0.75, 32, 2),
        'LILAC': (d, 8, 0.5, 32, 2),
        'PURPLE': (d, 12, 0.5, 32, 2),
        'SAGE_APPEND.*': (max(t, r), 12, 0.75, 32, 2),
        'LINX_VISUALISER': (d, 8, 0.5, 32, 1),
    }
    out = {name: allocation(*args) for name, args in specs.items()}
    # LINX2.3.1 submits config writers and image readers without a barrier.
    # A single plotting worker preserves FIFO completion before image reads.
    out['LINX_VISUALISER']['cpus'] = 1
    if rna:
        # Intermediate RNA BAM sizes are not known at launch. Resolve these
        # requests from the real process inputs when each task is submitted.
        out.update({name: dict(dynamic=True, **spec) for name, spec in RNA_RESOURCES.items()})

    return out


def redux_plan(libraries):
    return {row['sample_id']: allocation(units([row]), 16, 1.5, 64, 3)
            for row in libraries if row['role'] in ('tumor', 'normal')}


def render_config(resources, redux, completed_cpus=None, walltime_policy='legacy'):
    lines = ['// input-v6: task-local RNA resources; unchanged input-v4 DNA policies.',
             'process {', '    resourceLimits = [cpus: 64, memory: 768.GB, time: 14.d]']
    for name, v in resources.items():
        if v.get('dynamic'):
            continue
        time_value = fir_time_closure(v['time_hours']) if walltime_policy==FIR_WALLTIME_POLICY else str(v['time_hours'])+'.h'
        lines.extend([f"    withName: '{name}' {{", f"        cpus = {v['cpus']}",
                      f"        memory = {v['memory_gb']}.GB", f"        time = {time_value}", '    }'])
    lines.append("    withName: 'REDUX' {")
    for directive, field, suffix in [('cpus', 'cpus', ''), ('memory', 'memory_gb', '.GB'), ('time', 'time_hours', '.h')]:
        values = ', '.join(json.dumps(sample) + ':' + str(v[field]) + ('' if directive=='time' and walltime_policy==FIR_WALLTIME_POLICY else suffix) for sample, v in redux.items())
        ending = "value"
        if directive=='time' and walltime_policy==FIR_WALLTIME_POLICY:
            # Values are base hours; preserve the original sample binding.
            ending = "def hours = Math.ceil(value * (task.attempt == 1 ? 1d : 1.5d)).toLong(); if (hours > 168) throw new IllegalArgumentException('Fir time exceeds reviewed limit'); hours.h"
        guard = ""
        if directive=='time' and walltime_policy==FIR_WALLTIME_POLICY:
            guard = "if (!(task.attempt in [1,2])) throw new IllegalArgumentException('Fir supports one retry only'); "
        lines.append(f"        {directive} = {{ def value = [{values}][meta.sample_id]; "
                     "if (value == null) throw new IllegalArgumentException('Unbound REDUX sample'); " +guard+ending+" }")
    lines.extend(['    }', '}'])
    lines.append((Path(__file__).parent / 'conf/lane_alignment_resources.config').read_text())
    if any(v.get('dynamic') for v in resources.values()):
        lines.append(render_rna_config())
    if completed_cpus:
        # Preserve old command hashes so completed16CPU lanes remain CACHED.
        # New alignment tasks always use64CPUs; this is explicit resume history.
        values = ', '.join(json.dumps(tag) + ':' + str(cpu) for tag, cpu in completed_cpus.items())
        lines.extend(["process { withName: 'BWAMEM2_ALIGN' {",
            f"    cpus = {{ def old = [{values}][meta.id]; old == null ? 64 : old }}",
            '} }'])
    return '\n'.join(lines) + '\n'


def load_library(role, path):
    data = json.loads(path.read_text())
    if data['regions'] != 'ALL' or data['downsampling'] or data['excluded_flags'] != '0x900':
        raise ValueError('Only complete, non-downsampled primary-read recovery is accepted')
    if data['singleton_reads'] or data['other_reads'] or data['read_pairs'] <= 0:
        raise ValueError('Incomplete paired input')
    if data['primary_records'] != 2 * data['read_pairs']:
        raise ValueError('Source record accounting mismatch')
    for mate in ['R1', 'R2']:
        if Path(data['outputs'][mate]).stat().st_size != data['output_bytes'][mate]:
            raise ValueError('FASTQ changed after completion')
    return dict(role=role, sample_id=data['sample_id'], read_pairs=data['read_pairs'],
                fastq_bytes=sum(data['output_bytes'][k] for k in ['R1', 'R2']),
                completion=str(path.resolve()),
                completion_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def load_samplesheet(path):
    """Size existing BAM/FASTQ inputs; bytes are a proxy, never a read count.

    Ten GiB of compressed input per workload unit is a conservative alternative
    where no verified count is supplied. Existing names/paths remain unchanged;
    FASTQ lanes aggregate per sample, and duplicate source paths are refused.
    """
    groups, seen = {}, set()
    with path.open() as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        if row['filetype'] in ('bai', 'crai'):
            continue
        if row['filetype'] not in ('bam', 'cram', 'fastq'):
            raise ValueError('This entry accepts alignment or FASTQ inputs only')
        role = 'rna' if row['sequence_type'] == 'rna' else row['sample_type']
        key = (role, row['sample_id'])
        data = groups.setdefault(key, dict(role=role, sample_id=row['sample_id'],
            read_pairs=None, input_bytes=0, files=[], lanes=[], workload_basis='compressed_input_bytes_proxy'))
        paths = row['filepath'].split(';')
        if row['filetype'] == 'fastq' and len(paths) != 2:
            raise ValueError('Every FASTQ row must specify both mates')
        lane_bytes = 0
        for name in paths:
            p = Path(name)
            if str(p.resolve()) in seen:
                raise ValueError('Duplicate input path')
            seen.add(str(p.resolve()))
            if not p.is_file() or p.stat().st_size <= 0:
                raise ValueError(f'Input missing or empty: {p}')
            data['files'].append(dict(path=str(p.resolve()), bytes=p.stat().st_size))
            data['input_bytes'] += p.stat().st_size
            lane_bytes += p.stat().st_size
        if row['filetype'] == 'fastq' and row['sequence_type'] == 'dna':
            data['lanes'].append(dict(sample_id=row['sample_id'], role=role, files=paths,
                                     info=row.get('info', ''), **alignment_allocation(lane_bytes)))
    return list(groups.values())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    inputs = p.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--library', nargs=2, action='append', metavar=('ROLE', 'COMPLETION_JSON'))
    inputs.add_argument('--samplesheet', type=Path)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--evidence', type=Path, required=True)
    p.add_argument('--walltime-policy',choices=['legacy',FIR_WALLTIME_POLICY],
                   default=os.environ.get('WIGITS_WALLTIME_POLICY','legacy'))
    p.add_argument('--completed-alignment-cpus', type=Path,
                   help='Explicit completed task tags/CPU assignments for cache-preserving resume only')
    a = p.parse_args()
    libraries = (load_samplesheet(a.samplesheet) if a.samplesheet else
                 [load_library(role, Path(path)) for role, path in a.library])
    resources = plan(libraries)
    redux = redux_plan(libraries)
    if a.walltime_policy==FIR_WALLTIME_POLICY:
        apply_fir_walltimes(resources,redux)
    completed_cpus = json.loads(a.completed_alignment_cpus.read_text()) if a.completed_alignment_cpus else {}
    if any(not isinstance(cpu, int) or cpu < 1 or cpu > 64 for cpu in completed_cpus.values()):
        raise ValueError('Invalid completed alignment CPU assignment')
    a.out.write_text(render_config(resources, redux, completed_cpus,a.walltime_policy))
    a.evidence.write_text(json.dumps(dict(policy=POLICY, status='conservative measured-range allowance',
        created_at=datetime.now(timezone.utc).isoformat(), libraries=libraries, resources=resources,
        redux_samples=redux, completed_alignment_cpus=completed_cpus, walltime_policy=a.walltime_policy,
        alignment_lanes=[lane for row in libraries for lane in row.get('lanes', [])]), indent=2) + '\n')


if __name__ == '__main__':
    main()
