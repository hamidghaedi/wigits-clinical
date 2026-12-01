#!/usr/bin/env python3
"""Run one standard RSeQC diagnostic; preserve native text/tables for MultiQC."""
import argparse
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess

MODULES = ('bam_stat', 'inner_distance', 'infer_experiment', 'junction_annotation',
           'junction_saturation', 'read_distribution', 'read_duplication')


def command(module, bam, bed, prefix):
    args=[module+'.py','-i',str(bam)]
    if module not in ('bam_stat','read_duplication'):args+=['-r',str(bed)]
    if module in ('inner_distance','junction_annotation','junction_saturation','read_duplication'):
        args+=['-o',str(prefix)]
    return args


def allowance(module, bam_gib):
    # These tools are single-threaded. Independent modules can run concurrently.
    heavy=module in ('read_duplication','junction_saturation')
    return dict(cpus=1,memory_gib=min(512,max(16,int(bam_gib*(2 if heavy else 0.15))+1)),
                minutes=max(60,int(bam_gib*(5 if heavy else 3))+1))


def run(module,bam,bed,sample,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);prefix=out/sample
    args=command(module,bam,bed,prefix)
    extension='txt' if module in ('bam_stat','infer_experiment','read_distribution') else 'log'
    log=out/(sample+'.'+module+'.'+extension)
    env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME')}
    env.update(PYTHONNOUSERSITE='1')
    with log.open('w') as stream:
        subprocess.run(args,stdout=stream,stderr=subprocess.STDOUT,env=env,check=True)
    receipt=dict(module=module,version=version('RSeQC'),command=args,status='COMPLETE',
                 bam=str(bam),annotation_bed=str(bed),sampling='Native RSeQC defaults; no external downsampling')
    (out/(sample+'.rseqc.'+module+'.json')).write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--module',required=True,choices=MODULES)
    for name in ('bam','bed','sample','out'):p.add_argument('--'+name,required=True)
    a=p.parse_args();run(a.module,a.bam,a.bed,a.sample,a.out)
