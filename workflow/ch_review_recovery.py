#!/usr/bin/env python3
"""Review existing CH calls without invoking callers or changing native/RNA work."""
import argparse
import copy
import csv
import fcntl
import gzip
import json
from pathlib import Path
import shutil

from optional_extensions import SCHEMA, timestamp, write_json, collect_status, require_identifier
import chip_review_table

IDENTITY = ('case_id', 'normal_sample', 'tumour_sample', 'rna_sample', 'results_case_dir', 'native_genome')


def load(path):
    return json.loads(Path(path).read_text())


def selected(plan):
    if plan.get('schema_version') != SCHEMA or len(plan.get('cases', [])) != 1:
        raise ValueError('CH review expects exactly one bound optional case')
    case=plan['cases'][0]
    for key in ('case_id','normal_sample','tumour_sample'): require_identifier(case[key])
    if case.get('rna_sample'): require_identifier(case['rna_sample'])
    if case.get('native_genome') != 'GRCh38_hmf': raise ValueError('CH review requires the native GRCh38_hmf route')
    return case


def same_case(a, b):
    if any(a.get(k) != b.get(k) for k in IDENTITY):
        raise ValueError('Existing CH source disagrees with configured case/sample identity')


def review_plan(config, source):
    source = Path(source).resolve()
    plan = load(source/'source_plan.json')
    case, configured = selected(plan), selected(config)
    same_case(case, configured)
    lab = configured.get('laboratory', {})
    if (configured.get('options', {}).get('blood_ch') is not True
            or str(lab.get('normal_specimen_type', '')).strip().lower() != 'blood'
            or not lab.get('source')):
        raise ValueError('CH was not selected for a laboratory-confirmed blood normal')
    # Pure review needs no BAM, SAGE/PAVE container, FASTQ or new reference bundle.
    result = copy.deepcopy(plan)
    result['generated_at'] = timestamp()
    result['ch_review_source'] = str(source)
    return result


def annotated(source, case):
    name = case['case_id']+'.chip.annotated.vcf.gz'
    choices = [p for p in (source/'pave'/name, source/name) if p.is_file()]
    if len(choices) != 1:
        raise ValueError('Exactly one completed CH annotation VCF is required')
    return choices[0]


def run_review(plan, source, purity, out):
    source, out = Path(source).resolve(), Path(out).resolve()
    if source == out or source in out.parents or out in source.parents:
        raise ValueError('Recovery output must be separate from its preserved CH source')
    case = selected(plan); same_case(selected(load(source/'source_plan.json')), case)
    sid = case['case_id']; vcf = annotated(source, case)
    variants, summary = source/(sid+'.chip_variants.tsv'), source/(sid+'.chip_summary.json')
    if not variants.is_file() or not summary.is_file():
        raise ValueError('Completed CH curation and summary are required')
    with gzip.open(vcf, 'rt') as stream:
        samples = next((line.rstrip().split('\t')[9:] for line in stream if line.startswith('#CHROM')), [])
    if set(samples) != {case['normal_sample'], case['tumour_sample']}:
        raise ValueError('CH VCF sample identities disagree with the configured case')
    out.mkdir(parents=True, exist_ok=True)
    status = dict(case_id=sid, feature='blood_ch', started_at=timestamp(), status='RUNNING')
    write_json(out/'status.json', status)
    try:
        (out/'pave').mkdir(exist_ok=True)
        shutil.copy2(vcf, out/'pave'/vcf.name)
        index = Path(str(vcf)+'.tbi')
        if index.is_file(): shutil.copy2(index, out/'pave'/index.name)
        for p in (variants, summary): shutil.copy2(p, out/p.name)
        provenance = out/'reused_ch_provenance'; provenance.mkdir(exist_ok=True)
        for name in ('source_plan.json', 'status.json', 'commands.json'):
            p=source/name
            if p.is_file(): shutil.copy2(p, provenance/name)
        result = chip_review_table.main(['--annotated-vcf', str(out/'pave'/vcf.name),
            '--variants-tsv', str(out/variants.name), '--outdir', str(out), '--case', sid,
            '--blood-sample', case['normal_sample'], '--tumour-sample', case['tumour_sample'],
            '--purple-purity', str(purity)])
        if result != 0: raise ValueError('CH review did not complete')
        with (out/(sid+'.chip_review.tsv')).open() as stream:
            count = sum(1 for _ in csv.DictReader(stream, delimiter='\t'))
        expected = load(summary)['variants_reported']
        if count != expected: raise ValueError('Review did not preserve every curated CH variant')
        status.update(status='COMPLETED', reason='Existing CH calling/annotation/curation reused; review completed',
            reused_ch_source=plan.get('ch_review_source', str(source)), variants_reviewed=count,
            callers_rerun=False, native_rerun=False, rna_rerun=False)
        write_json(out/'source_plan.json', plan)
    except Exception as error:
        status.update(status='FAILED', reason=str(error)); raise
    finally:
        status['completed_at']=timestamp(); write_json(out/'status.json', status)


def adopt(run, recovery):
    run, recovery = Path(run).resolve(), Path(recovery).resolve()
    if not recovery.is_relative_to(run/'extensions/recovery'):
        raise ValueError('Recovery must belong to the original run')
    if load(run/'state/native_workflow_completed.json').get('status') != 'COMPLETED':
        raise ValueError('Completed native analysis is required')
    plan = load(recovery/'state/plan.json'); case=selected(plan); sid=case['case_id']
    same_case(case, selected(load(run/'package/optional_extensions.json')))
    source = recovery/'results'/sid/'blood_ch'
    receipt = load(source/'status.json')
    if receipt.get('status') != 'COMPLETED' or receipt.get('case_id') != sid:
        raise ValueError('Completed CH review receipt is required')
    # A prior RNA receipt, if present, must be preserved byte for byte.
    rna = run/'extensions/results'/sid/'rna_neoantigens/status.json'
    before_rna = rna.read_bytes() if rna.is_file() else None
    state=run/'extensions/state';state.mkdir(exist_ok=True)
    with (state/'ch_review_adoption.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        dest=run/'extensions/results'/sid/'blood_ch';dest.parent.mkdir(parents=True,exist_ok=True)
        marker=state/'ch_review_adopted.json'
        if dest.exists():
            if (marker.is_file() and load(marker).get('recovery') == str(recovery)
                    and load(dest/'status.json') == receipt):
                return load(marker)
            raise ValueError('Existing published CH output is protected; review before replacing it')
        temp=dest.with_name('blood_ch.review-staging')
        if temp.exists(): raise ValueError('Unfinished CH publication needs inspection')
        shutil.copytree(source,temp);temp.replace(dest)
        combined=collect_status(plan,run/'extensions/results')
        aggregate=state/'status.json'
        backup=state/('status.before-ch-review-'+timestamp().replace(':','')+'.json')
        if aggregate.exists(): shutil.copy2(aggregate,backup)
        write_json(aggregate,combined)
        if before_rna is not None and rna.read_bytes() != before_rna:
            raise ValueError('RNA completion receipt changed during CH adoption')
        result=dict(status='COMPLETED',recovery=str(recovery),adopted_ch=str(dest),
            previous_aggregate=str(backup),native_unchanged=True,rna_unchanged=True,recorded_at=timestamp())
        write_json(marker,result);return result


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    q=sub.add_parser('plan');q.add_argument('--config',required=True,type=Path);q.add_argument('--source',required=True,type=Path);q.add_argument('--out',required=True,type=Path)
    q=sub.add_parser('run');q.add_argument('--plan',required=True,type=Path);q.add_argument('--source',required=True,type=Path);q.add_argument('--purity',required=True,type=Path);q.add_argument('--outdir',required=True,type=Path)
    q=sub.add_parser('adopt');q.add_argument('--run-dir',required=True,type=Path);q.add_argument('--recovery',required=True,type=Path)
    a=p.parse_args()
    if a.action=='plan': write_json(a.out,review_plan(load(a.config),a.source))
    elif a.action=='run': run_review(load(a.plan),a.source,a.purity,a.outdir)
    else: print(json.dumps(adopt(a.run_dir,a.recovery)))

if __name__=='__main__': main()
