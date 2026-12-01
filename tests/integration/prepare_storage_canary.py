#!/usr/bin/env python3
"""Prepare a read-only-existing-metrics rendering test; no biological payloads."""
import argparse
from pathlib import Path
import json,shutil,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'workflow'))
import fir_data_management as dm
import case_laboratory_qc as qc

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-manifest',required=True);p.add_argument('--metrics-root',required=True);p.add_argument('--out',required=True);a=p.parse_args()
source=dm.read(a.source_manifest);out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
selected=source['samples'][:2];samples=[]
for s in selected:
    row=dict(s);root=out/'retained'/s['sample_id'];root.mkdir(parents=True,exist_ok=True)
    q=Path(a.metrics_root)/s['run_id']/'qc'
    for f in q.iterdir():
        if f.is_file() and (f.name.startswith(s['sample_id']+'.') or f.name.startswith(s['sample_id']+'_')):shutil.copy2(f,root/f.name)
    for key in ('bamtools_flags','source_versions'):
        f=Path(s[key]);shutil.copy2(f,root/f.name);row[key]=str(root/f.name)
    row['metrics_directory']=str(root);row['reuse']=qc.reuse(row)
    row['acquisition_run_id']=s['run_id'];row['run_id']='CASE_QC_CANARY'
    row['bam']='/deliberately-absent.bam';row['bai']='/deliberately-absent.bam.bai'
    for q in row['fastqs']:q.update(r1='/deliberately-absent-R1.fastq.gz',r2='/deliberately-absent-R2.fastq.gz')
    samples.append(row)
case=dict(source,scope='case',samples=samples,expected_samples={'CASE_QC_CANARY':[s['sample_id'] for s in samples]})
star=out/'synthetic-RNA.Log.final.out'
star.write_text('Number of input reads | 100\nUniquely mapped reads number | 90\nUniquely mapped reads % | 90%\nNumber of reads mapped to multiple loci | 5\n% of reads mapped to multiple loci | 5%\n')
case['additional_qc']=[str(star)]
dm.save(out/'case_manifest.json',case)
run=dict(case,scope='run',samples=[dict(s,run_id='RUN_QC_CANARY') for s in samples],expected_samples={'RUN_QC_CANARY':[s['sample_id'] for s in samples]})
dm.save(out/'run_manifest.json',run)
print(out)
