#!/usr/bin/env python3
"""MOHCCN minimum RNA metrics, retained before raw/BAM retirement."""
import argparse
import csv
from datetime import datetime
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

from fir_data_management import read, save, manifest, state, alignment, unique, project_directory, project_save, copy_project_tree,output_root,qc_record,qc_record_paths,relocate_qc
from case_laboratory_qc import metadata
import prepare_native_manifest as intake
from rseqc_qc import MODULES, allowance


def resources(cfg):
    root=Path(cfg['project_root'])/'resources'
    result=dict(criteria_id='MOHCCN Gold Cohort v1.3 / WGTS guideline v1.1, June2025',
        containers={k:str(root/'containers'/v) for k,v in dict(fastp_image='fastp-1.0.1--heae3180_0.sif',
            multiqc_image='multiqc-1.32--pyhdfd78af_0.sif').items()})
    result.update(cfg.get('rna_qc',{}))
    result.setdefault('rseqc_enabled',True)
    result.setdefault('rseqc_modules',list(MODULES) if result['rseqc_enabled'] else [])
    if len(set(result['rseqc_modules']))!=len(result['rseqc_modules']) or set(result['rseqc_modules'])-set(MODULES):
        raise ValueError('Unknown or duplicate RSeQC modules')
    if result['rseqc_enabled']:
        result.setdefault('annotation_bed',str(root/'qc/hg38_GENCODE_V44_Comprehensive.bed'))
        result.setdefault('annotation_label','GRCh38 GENCODE v44 BED12 (QC annotation; native analysis remains GENCODE v38)')
        result['containers'].setdefault('rseqc_image',str(root/'containers/rseqc-5.0.3.sif'))
    else:result['rseqc_modules']=[]
    return result


def raw_reference(cfg,acquisition,sid,star_log):
    index=cfg.get('rna_qc',{}).get('raw_reference_index')
    if not index or not star_log:return None
    records=read(index).get(acquisition,{})
    keys=[key for key in records if intake.sample_key(key)==intake.sample_key(sid)]
    if not keys:return None
    key=unique(keys,'raw RNA reference for '+sid);reference=dict(records[key])
    pairs=star_counts(Path(star_log))['star_input_pairs']
    # Prevent reuse of an old lane1-only summary for a complete multi-lane run.
    if not pairs or reference['raw_read_pairs']!=pairs:return None
    reference['files']={sid+name[len(key):] if name.startswith(key) else name:source for name,source in reference['files'].items()}
    return reference


def case_input(run,cfg,historical=False):
    run=Path(run);m=manifest(run)
    if 'rna' not in m['runnable_libraries']:return dict(status='NOT_APPLICABLE')
    lib=m['runnable_libraries']['rna'];sid=lib['sample_submitter_id']
    bam,bai=alignment(run,lib,m['case_id']);files=[f for f in m['files'] if f['sample_id']==sid]
    acquisition=unique(sorted({f['run_id'] for f in files}),'RNA acquisition run')
    prior_root=qc_record(cfg,'rna_analyses',m['analysis_id']).parent
    prior=read(prior_root/'metrics.json') if (prior_root/'metrics.json').is_file() else {}
    prior_valid=prior.get('status')=='COMPLETE' and prior.get('analysis_id')==m['analysis_id']
    prior_raw=prior_valid and any((prior_root/'report/qc').glob(sid+'_*.fastp.json'))
    pairs={}
    for f in files:pairs.setdefault((f['lane'],f.get('chunk','001')), {})[str(f['mate'])]=f
    fastqs=[];missing=False
    for (lane,chunk),mates in sorted(pairs.items()):
        if set(mates)!={'1','2'}:raise ValueError('RNA mate missing from generated case manifest')
        r1,r2=(Path(mates[x]['destination']) for x in ('1','2'))
        if not (r1.is_file() and r2.is_file()):
            if not historical and not prior_raw:raise ValueError('RNA raw QC must precede FASTQ retirement')
            missing=True;continue
        fastqs.append(dict(label=f'L{int(lane):03d}_C{chunk}',r1=str(r1),r2=str(r2),input_gib=(r1.stat().st_size+r2.stat().st_size)/2**30))
    if missing:fastqs=[]
    native_path=state(run)/'rna_qc.json'
    native=read(native_path).get(m['case_id'],{}) if native_path.is_file() else {}
    saved={};notes=[]
    for kind,suffix in [('star','.Log.final.out'),('markduplicates','.md.metrics')]:
        path=Path(native[kind]) if native.get(kind) else None
        retained=prior_root/'report/qc'/(sid+suffix)
        if (path is None or not path.is_file()) and prior_valid and retained.is_file():path=retained
        if (path is None or not path.is_file()) and historical:
            pattern='*Log.final.out' if kind=='star' else '*.md.metrics'
            paths=[p for p in (run/'work').glob('*/*/'+pattern) if p.is_file() and (kind=='star' or sid in p.name)]
            if len(paths)==1:path=paths[0]
        if path and path.is_file():saved[sid+suffix]=str(path)
        elif not historical:raise ValueError('Expected native RNA '+kind+' output before cleanup')
        else:notes.append('Native '+kind+' output unavailable; not reconstructed by realignment.')
    options=resources(cfg)
    if prior_valid:
        for path in (prior_root/'report/qc').iterdir():
            if path.is_file() and ('.rseqc.' not in path.name and not any(module in path.name for module in MODULES)):
                saved.setdefault(path.name,str(path))
        if any(name.endswith('.fastp.json') for name in saved):
            fastqs=[];missing=False
            notes.append('Raw QC reused from this exact analysis; no FASTQ rescan.')
    reused=raw_reference(cfg,acquisition,sid,saved.get(sid+'.Log.final.out')) if missing else None
    if reused:
        saved.update(reused['files']);missing=False
        notes.append('Original Phase1 raw QC reused: same RNA acquisition/library and exact raw-pair count as the current all-lane STAR input. Main table uses before-filtering values; native plots retain the original processing semantics. No FASTQ reconstruction.')
    isofox=list((run/'results'/m['case_id']/'isofox').glob('*.isf.summary.tsv'))
    if len(isofox)==1:saved[sid+'.isf.summary.tsv']=str(isofox[0])
    note=state(run)/'rna_source_notes.json';save(note,dict(notes=notes))
    saved[sid+'.source_notes.json']=str(note)
    site=read(cfg['site_config']);row=dict(run_id=m['case_id'],sample_id=sid,acquisition_run_id=acquisition,
        bam=str(bam),bai=str(bai),bam_gib=bam.stat().st_size/2**30,fastqs=fastqs,saved_files=saved,
        expected_lane_pairs=len(pairs),raw_qc_unavailable=('Historical raw RNA QC was not retained before processing FASTQs were retired.' if missing else ''),
        source_notes=notes)
    row['rseqc_modules']=options['rseqc_modules']
    row['rseqc_to_run']=options['rseqc_modules']
    row['rseqc_allowances']={module:allowance(module,row['bam_gib']) for module in row['rseqc_to_run']}
    data=dict(options,assay='rna' ,scope='case',samples=[row],phase=m['phase'],
        expected_samples={m['case_id']:[sid]},run_metadata={m['case_id']:metadata([lib])},
        logo=site['lab_qc']['logo'],css=site['lab_qc']['css'])
    path=state(run)/'rna_qc_manifest.json';save(path,data)
    return dict(status='READY',manifest=str(path),run_directory=str(run/'stages/rna_qc'))


def stage(data,report,cfg,analysis):
    site=read(cfg['site_config']);tool=site['lab_qc'].get('stager')
    if not tool:return
    requests=[dict(phase=data['phase'],run_id=r,analysis_id=analysis,source=str(report),
        filename=(analysis+'_rna_lab_multiqc_report.html' if data['scope']=='case' else r+'.rna.laboratory.multiqc_report.html'))
        for r in sorted({s['acquisition_run_id'] for s in data['samples']})]
    path=report.parent/'rna_delivery.json';project_save(path,dict(reports=requests),output_root(cfg))
    subprocess.run([sys.executable,tool,'--manifest',str(path),'--local-root',str(output_root(cfg))],check=True)


def retain(run,cfg):
    run=Path(run);m=manifest(run);data=read(state(run)/'rna_qc_manifest.json')
    source=run/'stages/rna_qc/results'/m['case_id']
    if not (source/'_SUCCESS').is_file():raise ValueError('RNA report/metrics have not completed')
    root=output_root(cfg)/'qc/rna_analyses'/m['analysis_id'];project_directory(root,output_root(cfg))
    copy_project_tree(source,root/'report',output_root(cfg))
    samples=[]
    for s in data['samples']:
        row=dict(s);row['metrics_directory']=str(root/'report/qc');samples.append(row)
    result=dict(status='COMPLETE',assay='rna',analysis_id=m['analysis_id'],samples=samples,
        criteria_id=data['criteria_id'],phase=data['phase'],run_directory=str(run),
        rseqc_modules=data['rseqc_modules'],annotation_label=data.get('annotation_label'))
    save(root/'metrics.json',result);save(state(run)/'rna_qc_retained.json',dict(status='COMPLETE',metrics=str(root/'metrics.json'),rseqc_modules=data['rseqc_modules']))
    stage(data,unique((root/'report').glob('*.multiqc_report.html'),'RNA report'),cfg,m['analysis_id'])
    return result


def redeliver(run,cfg):
    """Retry publication from retained products, never the RNA analysis."""
    run=Path(run);m=manifest(run);receipt=read(state(run)/'rna_qc_retained.json')
    metrics=relocate_qc(cfg,'rna_analyses',m['analysis_id'],receipt['metrics']);record=read(metrics);report=metrics.parent/'report'
    save(state(run)/'rna_qc_retained.json',dict(receipt,metrics=str(metrics)))
    data=dict(record,scope='case')
    stage(data,unique(report.glob('*.multiqc_report.html'),'retained RNA report'),cfg,m['analysis_id'])
    return dict(status='RETAINED_REPORT_REUSED',analysis_id=m['analysis_id'])


def aggregate(run_id,cfg,selections=()):
    site=read(cfg['site_config']);paths,phases=intake.source_paths(site,[]);labs,sources=intake.laboratory(paths,None,phases)
    expected={r['sample_submitter_id']:r for r in labs if r['_run_id']==run_id and r['analyte_type'].upper()=='RNA'}
    if not expected:raise ValueError('No RNA libraries in original laboratory manifest for '+run_id)
    selected=dict(v.split('=',1) for v in selections);candidates={sid:[] for sid in expected}
    for path in qc_record_paths(cfg,'rna_analyses'):
        record=read(path)
        if record.get('status')!='COMPLETE':continue
        for s in record['samples']:
            if s['sample_id'] in expected and s['acquisition_run_id']==run_id:candidates[s['sample_id']].append((record,s))
    samples=[];missing=[]
    for sid,options in candidates.items():
        if sid in selected:options=[o for o in options if o[0]['analysis_id']==selected[sid]]
        if len(options)>1:raise ValueError('Multiple RNA QC attempts for '+sid+'; use --select SAMPLE=ANALYSIS')
        if not options:missing.append(sid);continue
        record,s=options[0];row=dict(s,run_id=run_id)
        root=Path(row['metrics_directory']);row['reuse_files']={p.name:str(p) for p in root.iterdir()}
        if not row['reuse_files']:raise ValueError('Retained RNA metrics are absent: '+sid)
        samples.append(row)
    if not samples:raise ValueError('No retained RNA QC for '+run_id)
    data=dict(resources(cfg),assay='rna',scope='run',samples=samples,missing_samples=missing,
        original_expected_samples={run_id:sorted(expected)},expected_samples={run_id:[s['sample_id'] for s in samples]},
        phase=unique(sorted({r['phase'] for r in expected.values()}),'RNA phase'),
        run_metadata={run_id:metadata(list(expected.values()))},original_laboratory_sources=sources,
        logo=site['lab_qc']['logo'],css=site['lab_qc']['css'])
    path=output_root(cfg)/'qc/runs'/run_id/'rna_manifest.json';save(path,data)
    return dict(assay='rna',manifest=str(path),run_directory=str(path.parent/'rna'))


def raw_counts(paths):
    if not paths:return dict(raw_reads=None,raw_read_pairs=None,raw_gb=None,raw_q30_pct=None)
    reads=bases=q30=0
    for path in paths:
        row=read(path)['summary']['before_filtering'];reads+=row['total_reads'];bases+=row['total_bases'];q30+=row['q30_bases']
    return dict(raw_reads=reads,raw_read_pairs=reads/2,raw_gb=bases/1e9,raw_q30_pct=100*q30/bases if bases else None)


def star_counts(path):
    if not path.is_file():return dict(star_input_pairs=None,star_unique_pct=None,star_multimapped_pct=None)
    values={}
    for line in path.read_text().splitlines():
        if '|' in line:
            k,v=line.split('|',1);values[k.strip()]=v.strip().rstrip('%')
    return {k:float(values[v]) if v in values else None for k,v in dict(star_input_pairs='Number of input reads',
        star_unique_pct='Uniquely mapped reads %',star_multimapped_pct='% of reads mapped to multiple loci').items()}


def isofox_summary(path):
    result=dict(native_fragment_median=None,rrna_fraction_pct=None,coding_fraction_pct=None)
    if path.is_file():
        with path.open() as stream:row=next(csv.DictReader(stream,delimiter='\t'))
        if row.get('FragLength50th'):result['native_fragment_median']=float(row['FragLength50th'])
    # TotalFragments is genic-only; EnrichedGenePercent is not rRNA.
    return result


def prepare(args):
    m=read(args.manifest);samples=[s for s in m['samples'] if s['run_id']==args.run]
    if sorted(s['sample_id'] for s in samples)!=sorted(m['expected_samples'][args.run]):raise ValueError('RNA report membership differs')
    root=Path(args.metrics);dest=Path('qc');dest.mkdir()
    for path in root.iterdir():
        if path.is_file() and any(path.name.startswith(s['sample_id']) for s in samples) and (path.name.endswith(('.fastp.json','.fastp.html','.Log.final.out','.md.metrics','.isf.summary.tsv','.version.txt','.source_notes.json','.txt','.xls','.r','.R','.pdf','.log','.bed')) or ('.rseqc.' in path.name and path.suffix=='.json')):
            shutil.copy2(path,dest/path.name)
    shutil.copy2(args.logo,'logo.jpg');shutil.copy2(args.css,'report.css');data={};notes=[]
    for s in samples:
        sid=s['sample_id'];raw=list(dest.glob(sid+'_*.fastp.json'))
        if not raw and not s.get('raw_qc_unavailable'):raise ValueError('Required raw RNA QC is missing: '+sid)
        if s.get('raw_qc_unavailable'):notes.append(sid+': '+s['raw_qc_unavailable'])
        notes.extend(sid+': '+note for note in s.get('source_notes',[]))
        expected=set(s.get('rseqc_modules',[]))
        completed={read(p)['module'] for p in dest.glob(sid+'.rseqc.*.json') if read(p).get('status')=='COMPLETE'}
        if expected-completed:raise ValueError('RSeQC modules missing for '+sid+': '+', '.join(sorted(expected-completed)))
        row=raw_counts(raw);row.update(star_counts(dest/(sid+'.Log.final.out')))
        row.update(isofox_summary(dest/(sid+'.isf.summary.tsv')));data[sid]=row
        missing_diagnostics=set(m.get('rseqc_modules',[]))-completed
        if m.get('scope')=='run' and missing_diagnostics:
            notes.append(sid+': RSeQC not retained for '+', '.join(sorted(missing_diagnostics))+'. No BAM rescan during run aggregation.')
    if m.get('missing_samples'):notes.append('PARTIAL RUN: missing RNA libraries '+', '.join(m['missing_samples']))
    notes.append(m['criteria_id']+". Tier A: at least 80 million read pairs; sequencing guideline: >75% bases at Q30 for 2x150 bp. Queen's rRNA/coding/mean-insert values are guidance without fixed RNA cutoffs. Native fragment median is not a mean; unavailable rRNA/coding fractions are not inferred from ISOFOX enriched/genic counts.")
    if m.get('rseqc_enabled'):
        notes.append('Additional RSeQC diagnostics: '+m['annotation_label']+'. Read-distribution tags are not equivalent to a whole-library coding fraction or an rRNA estimate; native module sampling is recorded in retained receipts.')
    headers={k:dict(title=title,format='{:,.2f}',**extra) for k,title,extra in [
        ('raw_reads','Raw reads',{}),('raw_read_pairs','Raw read pairs',{}),('raw_gb','Raw Gb',{}),
        ('raw_q30_pct','Raw Q30',dict(suffix='%',max=100)),('star_input_pairs','STAR input pairs',{}),
        ('star_unique_pct','STAR uniquely mapped',dict(suffix='%',max=100)),('star_multimapped_pct','STAR multimapped',dict(suffix='%',max=100)),
        ('native_fragment_median','Native fragment median',dict(suffix=' bp')),('rrna_fraction_pct','rRNA fraction',dict(suffix='%')),('coding_fraction_pct','Coding fraction',dict(suffix='%'))]}
    from report_dates import report_metadata
    info=report_metadata(m.get('run_metadata',{}).get(args.run,{}))
    header=[{'Project':info.get('project_id','')},{'Pipeline Version':'native-intake/v1.6.0'},
        {('Case ID' if m['scope']=='case' else 'Run ID'):args.run}]
    header += [{label:info.get(key,'')} for key,label in [('batch_id','Batch ID'),('tissue_type','Tissue Type'),
        ('flowcell_id','Flowcell ID'),('run_date','Run Date'),('report_date','Report Date')]]
    config=dict(title='MOHCC RNA Report',subtitle=('Case: ' if m['scope']=='case' else 'Run: ')+args.run,
        custom_logo='logo.jpg',custom_logo_width=50,custom_logo_title='Marathon of Hope Cancer Centres Network',
        custom_css_files=['report.css'],show_analysis_paths=False,show_analysis_time=False,
        report_comment=' '.join(notes),report_header_info=header,
        module_order=[{name:dict(generalstats=False)} for name in (('fastp','star','picard','rseqc') if m.get('rseqc_enabled') else ('fastp','star','picard'))]+['custom_content'],
        custom_data=dict(rna_summary=dict(section_name='RNA library summary',plot_type='generalstats',pconfig=dict(id='rna_summary'),headers=headers,data=data)))
    save('multiqc_config.json',config);save('provenance/summary.json',data);save('provenance/input_manifest.json',m)
    save('provenance/release.json',dict(commit=args.commit))


def finalize(args):
    m=read(args.manifest);expected=sorted(m['expected_samples'][args.run]);report=Path(args.run+'.multiqc_report.html')
    archive=unique(Path('.').glob('*_data.zip'),'RNA MultiQC data ZIP')
    with zipfile.ZipFile(archive) as z:
        name=next(n for n in z.namelist() if n.endswith('multiqc_general_stats.txt'))
        rows=list(csv.DictReader(z.read(name).decode().splitlines(),delimiter='\t'))
    if sorted(r['Sample'] for r in rows)!=expected:raise ValueError('RNA report summary membership differs')
    if not report.is_file():raise ValueError('RNA HTML is missing')
    save('_SUCCESS',dict(status='REPORT_GENERATED',assay='rna',samples=expected,commit=args.commit))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['is-current','case-input','retain','redeliver','aggregate','deliver','prepare','finalize'])
    for name in ['config','run-dir','manifest','run','metrics','logo','css','commit']:p.add_argument('--'+name)
    p.add_argument('--allow-missing-fastq',action='store_true');p.add_argument('--select',action='append',default=[])
    a=p.parse_args()
    if a.action=='is-current':
        cfg=read(a.config);path=state(Path(a.run_dir))/'rna_qc_retained.json'
        current=read(path) if path.is_file() else {}
        sys.exit(0 if current.get('status')=='COMPLETE' and set(resources(cfg)['rseqc_modules']).issubset(current.get('rseqc_modules',[])) else 1)
    elif a.action=='prepare':prepare(a)
    elif a.action=='finalize':finalize(a)
    elif a.action=='case-input':print(json.dumps(case_input(a.run_dir,read(a.config),a.allow_missing_fastq)))
    elif a.action=='retain':print(json.dumps(retain(a.run_dir,read(a.config))))
    elif a.action=='redeliver':print(json.dumps(redeliver(a.run_dir,read(a.config))))
    elif a.action=='aggregate':print(json.dumps(aggregate(a.run,read(a.config),a.select)))
    else:
        cfg=read(a.config);root=output_root(cfg)/'qc/runs'/a.run
        m=read(root/'rna_manifest.json');stage(m,root/'rna/results'/a.run/(a.run+'.multiqc_report.html'),cfg,'run-level')


if __name__=='__main__':main()
