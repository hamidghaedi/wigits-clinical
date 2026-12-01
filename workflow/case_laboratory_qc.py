#!/usr/bin/env python3
"""Retain case/library QC and assemble acquisition-run MultiQC from small products.

Run discovery uses original laboratory CSVs. Multiple successful attempts require
explicit --select SAMPLE=ANALYSIS; missing libraries remain prominently disclosed.
No post-hoc BAM or FASTQ analysis, byte counting or raw-data hashing.
"""
import argparse
import csv
from datetime import datetime
from zoneinfo import ZoneInfo
import json
from pathlib import Path
import shutil
import subprocess
import sys

from fir_data_management import read,save,manifest,state,alignment,unique,project_directory,copy_project_tree,output_root,qc_record_paths,relocate_qc
import prepare_native_manifest as intake


def metadata(libraries):
    result={}
    for key in ('project_id','batch_id','flowcell_id','run_date'):
        result[key]='; '.join(sorted({r.get(key,'') for r in libraries if r.get(key,'')}))
    result['tissue_type']='; '.join(sorted({r.get('tissue_preservation_method','') for r in libraries if r.get('tissue_preservation_method','')}))
    result['report_date']=datetime.now(ZoneInfo('America/Toronto')).date().isoformat()
    return result


def case_input(run,cfg,allow_missing_fastq=False):
    run=Path(run).resolve();m=manifest(run);site=read(cfg['site_config']);samples=[]
    root=project_directory(output_root(cfg)/'qc/analyses'/m['analysis_id'],output_root(cfg))
    for kind,lib in m['runnable_libraries'].items():
        if kind=='rna':continue
        sid=lib['sample_submitter_id'];bam,bai=alignment(run,lib,m['case_id']);fq=[]
        files=[f for f in m['files'] if f['sample_id']==sid]
        acquisitions={f['run_id'] for f in files}
        if len(acquisitions)!=1:raise ValueError('Per-acquisition QC needs an explicit multi-run alignment binding')
        pairs={}
        for f in files:pairs.setdefault((f['lane'],f.get('chunk','001')), {})[str(f['mate'])]=f
        missing_raw=False
        for (lane,chunk),mates in sorted(pairs.items()):
            if set(mates)!={'1','2'}:raise ValueError('Missing mate in case SSOT')
            r1,r2=(Path(mates[x]['destination']) for x in ('1','2'))
            if allow_missing_fastq and not (r1.is_file() and r2.is_file()):
                missing_raw=True;continue
            fq.append(dict(label=f'L{int(lane):03d}_C{chunk}',r1=str(r1),r2=str(r2),input_gib=(r1.stat().st_size+r2.stat().st_size)/2**30))
        if missing_raw:fq=[]
        metrics=run/'results'/m['case_id']/'bamtools'/sid
        flags=metrics/(sid+'.bam_metric.flag_counts.tsv');summary=metrics/(sid+'.bam_metric.summary.tsv')
        # Published native metadata stays small and independent of work paths.
        versions=root/(sid+'.source_versions.json')
        published=run/'stages/alignment/results/pipeline_info/nf_core_oncoanalyser_software_mqc_versions.yml'
        if not published.exists():published=run/'results/pipeline_info/nf_core_oncoanalyser_software_mqc_versions.yml'
        if published.exists():shutil.copy2(published,versions)
        else:save(versions,{})
        samples.append(dict(run_id=m['case_id'],acquisition_run_id=next(iter(acquisitions)),sample_id=sid,
            bam=str(bam),bai=str(bai),bam_gib=bam.stat().st_size/2**30,
            bamtools_flags=str(flags),bamtools_summary=str(summary),source_versions=str(versions),fastqs=fq,
            raw_qc_unavailable=('Processing FASTQs were retired before raw QC was retained; raw yield/Q30 unavailable.' if missing_raw else '')))
    profile=unique(site['lab_qc']['reference_profiles'],'reference profile')
    data=dict(scope='case',samples=samples,expected_samples={m['case_id']:[s['sample_id'] for s in samples]},
              reference=profile['reference'],fai=profile['fai'],logo=site['lab_qc']['logo'],css=site['lab_qc']['css'])
    data['run_metadata']={m['case_id']:metadata(list(m['runnable_libraries'].values()))}
    data['additional_qc']=list(read(state(run)/'rna_qc.json').get(m['case_id'],{}).values())
    save(state(run)/'case_qc_manifest.json',data);return data


def retain_case(run,cfg):
    run=Path(run).resolve();m=manifest(run);data=read(state(run)/'case_qc_manifest.json')
    source=run/'stages/lab_qc/results'/m['case_id']
    if not (source/'_SUCCESS').is_file():raise ValueError('Per-case QC has not completed')
    dest=output_root(cfg)/'qc/analyses'/m['analysis_id']
    copy_project_tree(source,dest/'report',output_root(cfg))
    samples=[]
    for s in data['samples']:
        row=dict(s);sid=s['sample_id'];root=dest/'libraries'/sid;root.mkdir(parents=True,exist_ok=True)
        for p in (source/'qc').iterdir():
            if p.is_file() and (p.name.startswith(sid+'.') or p.name.startswith(sid+'_')):shutil.copy2(p,root/p.name)
        for key in ('bamtools_flags','source_versions'):
            p=Path(s[key]);shutil.copy2(p,root/p.name);row[key]=str(root/p.name)
        row['metrics_directory']=str(root);samples.append(row)
    # Retain RNA STAR/duplicate-marking QC, even though coverage summary is DNA.
    rna=dest/'rna';rna.mkdir(exist_ok=True)
    for p in (run/'stages/alignment/results'/m['case_id']).rglob('*'):
        if p.is_file() and p.suffix not in ('.bam','.bai') and ('star' in str(p).lower() or 'markdup' in p.name.lower()):
            rel=p.relative_to(run/'stages/alignment/results'/m['case_id']);q=rna/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,q)
    result=dict(status='COMPLETE',case_id=m['case_id'],analysis_id=m['analysis_id'],samples=samples,
                source_files=m['source_files'],case_manifest=str(run/'package/case_manifest.json'))
    save(dest/'metrics.json',result)
    stage_case_reports(run,cfg,m,source)
    return result


def redeliver_case(run,cfg):
    m=manifest(run);record=relocate_qc(cfg,'analyses',m['analysis_id'])
    stage_case_reports(run,cfg,m,record.parent/'report')
    return dict(status='RETAINED_REPORT_REUSED',metrics=str(record))


def stage_case_reports(run,cfg,m,source):
    site=read(cfg['site_config']);tool=site['lab_qc'].get('stager')
    if not tool:return
    root=output_root(cfg)/'qc/analyses'/m['analysis_id']
    mapping=root/'delivery.json'
    runs=sorted({f['run_id'] for f in m['files'] if f['sample_id'] in {s['sample_submitter_id'] for k,s in m['runnable_libraries'].items() if k!='rna'}})
    report=unique(source.glob('*.multiqc_report.html'),'case QC HTML')
    save(mapping,dict(reports=[dict(phase=m['phase'],run_id=r,analysis_id=m['analysis_id'],source=str(report),filename=m['analysis_id']+'_lab_multiqc_report.html') for r in runs]))
    subprocess.run([sys.executable,tool,'--manifest',str(mapping),'--local-root',str(output_root(cfg))],check=True)


def deliver_aggregate(run_id,cfg):
    root=output_root(cfg)/'qc/runs'/run_id;m=read(root/'manifest.json')
    site=read(cfg['site_config']);tool=site['lab_qc'].get('stager')
    if not tool:return dict(status='STAGED_PROJECT_QC',path=str(root))
    phase=m['phase'];report=root/'results'/run_id/(run_id+'.multiqc_report.html')
    mapping=root/'delivery.json';save(mapping,dict(reports=[dict(phase=phase,run_id=run_id,analysis_id='run-level',source=str(report),filename=run_id+'.multiqc_report.html')]))
    subprocess.run([sys.executable,tool,'--manifest',str(mapping),'--local-root',str(output_root(cfg))],check=True)
    return read(mapping)


def reuse(s):
    root=Path(s['metrics_directory']);sid=s['sample_id'];files={p.name:str(p) for p in root.iterdir() if p.is_file()}
    fastp={k:v for k,v in files.items() if '.fastp.' in k}
    insert={k:v for k,v in files.items() if k.startswith(sid+'.insert_size') or k==sid+'.picard.version.txt'}
    coverage={k:v for k,v in files.items() if k in (sid+'.wgs_metrics.txt',sid+'.bammetrics.version.txt',sid+'.coverage.bed',sid+'.coverage.interval_list')}
    required=[sid+'.wgs_metrics.txt',sid+'.insert_size_metrics.txt',sid+'.bammetrics.version.txt',sid+'.picard.version.txt']
    required += [sid+'_'+q['label']+'.fastp.'+suffix for q in s['fastqs'] for suffix in ('json','html','version.txt')]
    if any(n not in files for n in required):raise ValueError('Retained metrics incomplete: '+sid)
    result=dict(insert=dict(files=insert),coverage=dict(files=coverage,producer='parabricks.bammetrics'))
    if s['fastqs']:result['fastp']=dict(files=fastp)
    return result


def aggregate(run_id,cfg,selections=(),assay="auto"):
    site=read(cfg['site_config']);paths,phases=intake.source_paths(site,[]);labs,sources=intake.laboratory(paths,None,phases)
    expected={r['sample_submitter_id']:r for r in labs if r['_run_id']==run_id and r['analyte_type'].upper()=='DNA'}
    has_rna=any(r['_run_id']==run_id and r['analyte_type'].upper()=='RNA' for r in labs)
    if assay=='auto' and expected and has_rna:raise ValueError('Mixed DNA/RNA run; choose --assay dna or --assay rna')
    if assay=='rna' or (assay=='auto' and not expected):
        from rna_laboratory_qc import aggregate as aggregate_rna
        return aggregate_rna(run_id,cfg,selections)
    selected=dict(x.split('=',1) for x in selections);candidates={sid:[] for sid in expected}
    for p in qc_record_paths(cfg,'analyses'):
        entry=read(p)
        if entry.get('status')!='COMPLETE':continue
        for s in entry['samples']:
            if s['sample_id'] in expected and s['acquisition_run_id']==run_id:
                candidates[s['sample_id']].append((entry['analysis_id'],s))
    samples=[];missing=[]
    for sid,options in candidates.items():
        if sid in selected:options=[o for o in options if o[0]==selected[sid]]
        if len(options)>1:raise ValueError('Multiple QC attempts for '+sid+': '+', '.join(o[0] for o in options)+'; use --select SAMPLE=ANALYSIS')
        if not options:missing.append(sid);continue
        row=dict(options[0][1]);row['run_id']=run_id;row['reuse']=reuse(row);samples.append(row)
    if not samples:raise ValueError('No retained per-case QC for '+run_id)
    if missing:print('WARNING: partial run; missing libraries: '+', '.join(missing),file=sys.stderr)
    profile=unique(site['lab_qc']['reference_profiles'],'reference profile')
    result=dict(scope='run',samples=samples,expected_samples={run_id:[s['sample_id'] for s in samples]},
        original_expected_samples={run_id:sorted(expected)},missing_samples=missing,original_laboratory_sources=sources,
        run_notes={run_id:('PARTIAL RUN: missing libraries '+', '.join(missing)) if missing else 'All original laboratory DNA libraries represented.'},
        reference=profile['reference'],fai=profile['fai'],logo=site['lab_qc']['logo'],css=site['lab_qc']['css'])
    phases={r['phase'] for r in expected.values()}
    if len(phases)!=1:raise ValueError('Run has ambiguous laboratory phase')
    result['phase']=next(iter(phases))
    result['run_metadata']={run_id:metadata(list(expected.values()))}
    folder=output_root(cfg)/'qc/runs'/run_id;folder.mkdir(parents=True,exist_ok=True)
    save(folder/'manifest.json',result);return dict(manifest=str(folder/'manifest.json'),run_directory=str(folder))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['case-input','retain-case','redeliver-case','aggregate','deliver-aggregate'])
    p.add_argument('--run-dir',type=Path);p.add_argument('--config',required=True);p.add_argument('--run-id');p.add_argument('--select',action='append',default=[]);p.add_argument('--allow-missing-fastq',action='store_true');p.add_argument('--assay',choices=['auto','dna','rna'],default='auto')
    a=p.parse_args();cfg=read(a.config)
    if a.action=='aggregate':result=aggregate(a.run_id,cfg,a.select,a.assay)
    elif a.action=='deliver-aggregate':result=deliver_aggregate(a.run_id,cfg)
    elif a.action=='case-input':result=case_input(a.run_dir,cfg,a.allow_missing_fastq)
    elif a.action=='redeliver-case':result=redeliver_case(a.run_dir,cfg)
    else:result=retain_case(a.run_dir,cfg)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
