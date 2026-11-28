#!/usr/bin/env python3
"""Native stage-boundary helpers; preserve RNA QC when restarting from BAMs."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from fir_data_management import config,read,save,state,manifest,checkpoint,now,retain_compact,inside

ANCHOR='    //\n    // SUBWORKFLOW: Run REDUX for DNA alignments\n'
HOOK='''    // Restore measured RNA alignment QC from the retained native preparation.
    if (System.getenv('WIGITS_RESTART_RNA_QC')) {
        def retainedRnaQc = new groovy.json.JsonSlurper().parse(new File(System.getenv('WIGITS_RESTART_RNA_QC')))
        ch_align_rna_qc_tumor_out = ch_inputs.map { meta ->
            def bound = retainedRnaQc[meta.group_id] ?: [:]
            [meta, bound.star ? file(bound.star, checkIfExists:true) : [], bound.markduplicates ? file(bound.markduplicates, checkIfExists:true) : []]
        }
    }

'''


def adopt(run,cfg):
    run=Path(run).resolve();m=manifest(run);source=run/'stages/alignment/results'/m['case_id']
    target=run/'results'/m['case_id'];target.mkdir(parents=True,exist_ok=True)
    plan=state(run)/'adoption.json'
    if plan.exists():items=read(plan)
    else:
        items=[]
        for p in sorted(source.rglob('*')):
            if p.is_file():
                if p.is_symlink():raise ValueError('Managed publication requires independent copies')
                dest=target/p.relative_to(source)
                if dest.exists():raise ValueError('Do not replace an existing analytical product: '+str(dest))
                items.append(dict(source=str(p),destination=str(dest),bytes=p.stat().st_size))
        save(plan,items)
    for item in items:
        p=Path(item['source']);dest=Path(item['destination']);dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():
            if dest.stat().st_size!=item['bytes']:raise ValueError('Adoption destination changed: '+str(dest))
            continue
        if p.stat().st_size!=item['bytes']:raise ValueError('Adoption source changed: '+str(p))
        p.rename(dest)
    saved=state(run)/'rna_qc';saved.mkdir(parents=True,exist_ok=True);rna={}
    if 'rna' in m['runnable_libraries']:
        root=run/'stages/alignment/work'
        for kind,pattern in [('star','*Log.final.out'),('markduplicates','*.metrics')]:
            matches=[p for p in root.rglob(pattern) if p.is_file() and not p.is_symlink()]
            if len(matches)!=1:raise ValueError('Expected one native RNA '+kind+' QC product')
            dest=saved/matches[0].name;shutil.copy2(matches[0],dest);rna[kind]=str(dest)
    save(state(run)/'rna_qc.json',{m['case_id']:rna})
    # No cleanup occurs until the independent checkpoint and case QC complete.
    save(state(run)/'alignment_completed.json',dict(status='COMPLETED',recorded_at=now()))
    return checkpoint(run,cfg)


def prepare_source(run,cfg):
    m=manifest(run);site=read(cfg['site_config']);source=Path(site['native_source']).resolve()
    if cfg.get('managed_native_source'):
        result=read(Path(cfg['managed_native_source'])/'managed_source.json');result['source']=cfg['managed_native_source'];return result
    base=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    root=Path(cfg['project_root'])/'releases/oncoanalyser-managed';root.mkdir(parents=True,exist_ok=True)
    target=root/(base[:12]+'-'+hashlib.sha256(HOOK.encode()).hexdigest()[:12]);receipt=target/'managed_source.json'
    with (root/'.prepare.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if receipt.exists():return read(receipt)
        if target.exists():raise ValueError('Incomplete prepared source; inspect '+str(target))
        subprocess.run(['git','clone','--quiet','--shared',str(source),str(target)],check=True)
        subprocess.run(['git','-C',str(target),'checkout','--quiet','--detach',base],check=True)
        path=target/'workflows/wgts.nf';text=path.read_text()
        if text.count(ANCHOR)!=1:raise ValueError('Native RNA-QC hook anchor differs')
        path.write_text(text.replace(ANCHOR,HOOK+ANCHOR))
        subprocess.run(['git','-C',str(target),'add','workflows/wgts.nf'],check=True)
        subprocess.run(['git','-C',str(target),'commit','--quiet','-m','Restore retained RNA QC for existing-alignment restart'],check=True)
        with (target/'.git/info/exclude').open('a') as f:f.write('\nmanaged_source.json\n')
        result=dict(source=str(target),base_commit=base,commit=subprocess.check_output(['git','-C',str(target),'rev-parse','HEAD'],text=True).strip())
        save(receipt,result);return result


def complete(run,cfg,native=False):
    run=Path(run);path=run/'state/native_workflow_completed.json' if native else state(run)/'analysis_completed.json'
    save(path,dict(status='COMPLETED',native_exit=0,run_id=manifest(run)['analysis_id'],recorded_at=now()))
    if not native:retain_compact(run,cfg)
    return read(path)


def existing_input(run,cfg):
    run=Path(run);receipt=read(run/'state/native_workflow_completed.json')
    if receipt.get('status')!='COMPLETED' or receipt.get('native_exit')!=0:
        raise ValueError('Existing native analysis has not completed')
    m=manifest(run);saved=state(run)/'rna_qc';saved.mkdir(parents=True,exist_ok=True);rna={}
    if 'rna' in m['runnable_libraries']:
        sid=m['runnable_libraries']['rna']['sample_submitter_id']
        for kind,pattern in [('star','*Log.final.out'),('markduplicates','*.metrics')]:
            matches=[p for p in (run/'work').rglob(pattern) if p.is_file() and not p.is_symlink() and (kind=='star' or sid in p.name)]
            if len(matches)!=1:raise ValueError('Expected one retained RNA '+kind+' file for '+sid)
            dest=saved/matches[0].name;shutil.copy2(matches[0],dest);rna[kind]=str(dest)
    save(state(run)/'rna_qc.json',{m['case_id']:rna})
    save(state(run)/'alignment_completed.json',dict(status='COMPLETED',source='existing native completion receipt',recorded_at=now()))
    return checkpoint(run,cfg)


def existing_complete(run,cfg,recovery=None):
    run=Path(run);job=(run/'state/head_job.txt').read_text().strip()
    reply=subprocess.check_output(['sacct','-n','-X','-j',job,'--format=State,ExitCode','-P'],text=True)
    rows=[r.split('|')[:2] for r in reply.splitlines() if r.strip()]
    if rows!=[['COMPLETED','0:0']]:
        if recovery is None:raise ValueError('Original selected analysis has not completed successfully; use --qc-only and retain BAMs')
        recovery=inside(recovery,run/'extensions/recovery')
        recovered=read(recovery/'state/status.json')
        record=read(run/'state/native_workflow_completed.json')
        if record.get('status')!='COMPLETED' or record.get('native_exit')!=0:
            raise ValueError('Original native workflow has not completed')
        case=manifest(run)['case_id']
        selected=[c for c in recovered['cases'] if c['case_id']==case]
        if len(selected)!=1 or any(selected[0][k]['status'] not in {'COMPLETED','NOT_SELECTED','NOT_ELIGIBLE','NOT_APPLICABLE'} for k in ('blood_ch','rna_neoantigens')):
            raise ValueError('Selected recovered extensions are not complete')
        job=(recovery/'state/head_job.txt').read_text().strip()
        reply=subprocess.check_output(['sacct','-n','-X','-j',job,'--format=State,ExitCode','-P'],text=True)
        if [r.split('|')[:2] for r in reply.splitlines() if r.strip()]!=[['COMPLETED','0:0']]:
            raise ValueError('Selected recovery head has not completed successfully')
    return complete(run,cfg)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['adopt-alignment','source','native-complete','complete','existing-input','existing-complete']);p.add_argument('--run-dir',type=Path,required=True);p.add_argument('--config',required=True);p.add_argument('--recovery-run',type=Path)
    a=p.parse_args();cfg=config(a.config);inside(a.run_dir,Path(cfg['scratch_root'])/'analysis')
    if a.action=='adopt-alignment':out=adopt(a.run_dir,cfg)
    elif a.action=='source':
        out=prepare_source(a.run_dir,cfg);save(state(a.run_dir)/'native_source.json',out)
    elif a.action=='existing-input':out=existing_input(a.run_dir,cfg)
    elif a.action=='existing-complete':out=existing_complete(a.run_dir,cfg,a.recovery_run)
    else:out=complete(a.run_dir,cfg,a.action=='native-complete')
    print(json.dumps(out))

if __name__=='__main__':main()
