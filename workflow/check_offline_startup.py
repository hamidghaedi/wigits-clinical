#!/usr/bin/env python3
"""Check cached assets and launch native --help offline; never submit analysis."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess

HERE=Path(__file__).resolve().parent
NARVAL_JAVA17=Path('/cvmfs/soft.computecanada.ca/easybuild/software/2023/x86-64-v3/Core/java/17.0.21')


def check(config,out,run=subprocess.run):
    cfg=json.loads(Path(config).read_text());out=Path(out);out.mkdir(parents=True,exist_ok=True)
    root=Path(cfg['project_root']);source=Path(cfg['native_source'])
    plugin=root/'resources/nextflow/plugins/nf-schema-2.7.2'
    required=['classes/META-INF/MANIFEST.MF','classes/META-INF/extensions.idx','classes/META-INF/spec.json',
              'lib/jmail-1.6.3.jar','lib/json-20240303.jar','lib/json-schema-1.5.0.jar']
    for relative in required:
        path=plugin/relative
        if not path.is_file() or path.stat().st_size==0:raise ValueError('Cached plugin file missing: '+str(path))
    inventory=json.loads((HERE/'assets/native_container_inventory.json').read_text())
    container_dir=root/'resources/containers';checked=[]
    for name,size in inventory.items():
        p=container_dir/name
        if not p.is_file() or p.stat().st_size!=size:raise ValueError('Cached image absent or size differs: '+str(p))
    images=sorted(p for p in container_dir.iterdir() if p.suffix in ('.img','.sif'))
    for path in images:
        run(['apptainer','inspect',str(path)],check=True,text=True,capture_output=True,timeout=60)
        checked.append(path.name)
    env=dict(os.environ,NXF_OFFLINE='true',NXF_PLUGINS_DIR=str(plugin.parent),
             NXF_APPTAINER_CACHEDIR=str(container_dir),NXF_SINGULARITY_CACHEDIR=str(container_dir),
             NXF_ANSI_LOG='false',WIGITS_SLURM_ACCOUNT=cfg['account'],
             WIGITS_APPTAINER_MODULE=cfg['apptainer_module'])
    env.pop('SBATCH_DEPENDENCY',None)
    # The Narval site selects the validated JVM shim. Check that exact binding
    # on the worker before admitting analyses; no reference or patient input.
    if cfg.get('site') == 'narval':
        shim=HERE/'esvee_java17.sh'
        if not os.access(shim,os.X_OK):shim.chmod(shim.stat().st_mode | 0o100)
        java17=NARVAL_JAVA17
        if not (java17/'bin/java').is_file():raise ValueError('Narval Java17 runtime missing: '+str(java17))
        image=container_dir/'quay.io-biocontainers-hmftools-esvee-2.0.1--hdfd78af_0.img'
        reply=run(['apptainer','exec','--bind',
                   '/cvmfs/soft.computecanada.ca:/cvmfs/soft.computecanada.ca:ro',
                   '--bind',str(java17)+':/opt/wigits-jdk17:ro',
                   '--bind',str(shim)+':/usr/local/bin/java:ro',str(image),
                   'esvee','-Xmx1g','-version'],check=True,text=True,capture_output=True,timeout=120)
        (out/'esvee_java17.stdout.txt').write_text(reply.stdout)
        (out/'esvee_java17.stderr.txt').write_text(reply.stderr)
        if 'Esvee version 2.0.1' not in reply.stdout+reply.stderr:
            raise ValueError('Expected native ESVEE version not produced using Java17')
        env['WIGITS_WORKFLOW_DIR']=str(HERE)
    command=['nextflow','run',str(source),'-profile','apptainer',
             '-c',str(HERE/'conf/narval.config'),'-c',str(Path(cfg['reference_root'])/'reference_data.config'),
             '--mode','wgts','--genome','GRCh38_hmf','--help','--outdir',str(out/'results'),'-work-dir',str(out/'work')]
    reply=run(command,env=env,cwd=out,text=True,capture_output=True,timeout=600)
    (out/'startup.stdout.txt').write_text(reply.stdout);(out/'startup.stderr.txt').write_text(reply.stderr)
    if reply.returncode:raise ValueError('Offline startup failed; see '+str(out/'startup.stderr.txt'))
    if 'oncoanalyser' not in reply.stdout.lower():raise ValueError('Expected native help was not produced')
    result=dict(status='PASS',node=socket.gethostname(),NXF_OFFLINE=env['NXF_OFFLINE'],plugin='nf-schema@2.7.2',
                required_native_images=len(inventory),inspected_images=checked,command=command,analysis_submitted=False)
    (out/'completion.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();check(a.config,a.out)

if __name__=='__main__':main()
