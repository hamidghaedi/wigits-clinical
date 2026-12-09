#!/usr/bin/env python3
"""Fir storage lifecycle. Preview by default; only --apply retires literal files.

Native alignment checkpoint -> per-case QC -> early cleanup -> native downstream
-> independent Globus nearline/RC2 return. No CRAM conversion or raw-source probe.
"""
import argparse
import csv
from datetime import datetime, timezone, timedelta
import fcntl
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import uuid

VERSION = '1.3.0'
HERE = Path(__file__).resolve().parent
_CONTROLLERS = []  # Keep background Popen handles until they can be reaped.


def read(path): return json.loads(Path(path).read_text())
def save(path, data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.writing');temp.write_text(json.dumps(data,indent=2)+'\n');os.replace(temp,path)
def now(): return datetime.now(timezone.utc).isoformat()

def output_root(cfg):
    """Writable runtime products are separate from persistent source/resources."""
    root=Path(cfg.get('output_root',cfg['project_root']))
    resolved=root.resolve()
    if not any(resolved==Path(cfg[k]).resolve() or resolved.is_relative_to(Path(cfg[k]).resolve()) for k in ('project_root','scratch_root') if k in cfg):
        raise ValueError('Output root is outside configured worker storage: '+str(root))
    return root


def qc_record_paths(cfg,kind):
    # Explicit output root wins for the same analysis; never select by timestamp.
    roots=[output_root(cfg)/'qc'/kind,Path(cfg['project_root'])/'qc'/kind]
    found={}
    for root in roots:
        for path in sorted(root.glob('*/metrics.json')):found.setdefault(path.parent.name,path)
    return list(found.values())


def qc_record(cfg,kind,analysis):
    return next((p for p in qc_record_paths(cfg,kind) if p.parent.name==analysis),output_root(cfg)/'qc'/kind/analysis/'metrics.json')


def relocate_qc(cfg,kind,analysis,source_path=None):
    """Reuse a completed legacy cache without writing back to its old directory."""
    source=Path(source_path) if source_path else qc_record(cfg,kind,analysis);target=output_root(cfg)/'qc'/kind/analysis
    if source.parent.resolve()==target.resolve():return source
    record=read(source)
    if record.get('status')!='COMPLETE':raise ValueError('Legacy QC is not complete: '+str(source))
    copy_project_tree(source.parent,target,output_root(cfg))
    old=source.parent.resolve()
    def rebound(value):
        if isinstance(value,dict):return {k:rebound(v) for k,v in value.items()}
        if isinstance(value,list):return [rebound(v) for v in value]
        if isinstance(value,str) and value.startswith('/'):
            path=Path(value).resolve()
            if path==old or path.is_relative_to(old):return str(target/path.relative_to(old))
        return value
    project_save(target/'metrics.json',rebound(record),output_root(cfg))
    return target/'metrics.json'

def project_directory(path, project_root):
    """Keep destination group inheritance; source directory modes are not portable."""
    root=Path(project_root).resolve();path=Path(path).resolve()
    relative=path.relative_to(root);root.mkdir(parents=True,exist_ok=True);gid=root.stat().st_gid
    for directory in (root, *(root/Path(*relative.parts[:i]) for i in range(1,len(relative.parts)+1))):
        directory.mkdir(exist_ok=True)
        if directory.stat().st_gid!=gid:os.chown(directory,-1,gid)
        mode=stat.S_IMODE(directory.stat().st_mode)
        if not mode & stat.S_ISGID:directory.chmod(mode|stat.S_ISGID)
    return path


def project_save(path, data, project_root):
    path=Path(path);project_directory(path.parent,project_root)
    gid=path.parent.stat().st_gid
    for previous in (path,path.with_name(path.name+'.writing')):
        if previous.exists() and not previous.is_symlink() and previous.stat().st_gid!=gid:os.chown(previous,-1,gid)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,prefix='.retained-json-',delete=False) as f:
            temporary=Path(f.name)
            json.dump(data,f,indent=2);f.write('\n')
        temporary.chmod(stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o640)
        os.replace(temporary,path)
    except OSError as error:
        raise OSError(error.errno,'Project metadata write failed: '+str(error),str(path)) from error
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)


def copy_project_file(source, destination):
    """Reuse a normal copy2 result; replace changed files only after copy succeeds."""
    source=Path(source);destination=Path(destination);temporary=None
    try:
        source_stat=source.stat()
        if destination.is_file() and not destination.is_symlink():
            retained=destination.stat()
            if (source_stat.st_size,source_stat.st_mtime_ns)==(retained.st_size,retained.st_mtime_ns):
                return str(destination)
        with tempfile.NamedTemporaryFile(dir=destination.parent,prefix='.retained-copy-',delete=False) as f:
            temporary=Path(f.name)
        shutil.copy2(source,temporary)
        os.replace(temporary,destination)
        return str(destination)
    except OSError as error:
        raise OSError(error.errno,'Retaining '+str(source)+' -> '+str(destination)+': '+str(error),str(destination)) from error
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)


def copy_project_tree(source, destination, project_root, ignore=None):
    """Copy retained files without copying scratch directory modes onto project."""
    source=Path(source);destination=project_directory(destination,project_root)
    entries=list(source.iterdir());omitted=set(ignore(str(source),[p.name for p in entries]) if ignore else ())
    for entry in entries:
        if entry.name in omitted:continue
        target=destination/entry.name
        if entry.is_dir():
            copy_project_tree(entry,target,project_root,ignore)
        else:
            if target.exists() and not target.is_symlink() and target.stat().st_gid!=destination.stat().st_gid:
                os.chown(target,-1,destination.stat().st_gid)
            copy_project_file(entry,target)
    return str(destination)

def inside(path, root):
    p=Path(path).resolve();root=Path(root).resolve()
    if p==root or not p.is_relative_to(root):raise ValueError('Path outside configured tree: '+str(path))
    return p

def config(path):
    cfg=read(path)
    if cfg.get('worker')!='fir':raise ValueError('Only the Fir storage policy is implemented')
    return cfg

def transfer_environment():
    env=dict(os.environ)
    for key in ('PYTHONPATH','PYTHONHOME'):env.pop(key,None)
    env['PYTHONNOUSERSITE']='1'
    return env


def preflight(cfg):
    cli=cfg.get('globus','globus')
    if not shutil.which(cli):raise ValueError('Globus CLI is unavailable on this worker; set the existing executable path in the Fir policy before submitting')
    client=Globus(cli,timeout=cfg.get('globus_timeout_seconds',300))
    client.call('whoami')
    for endpoint,path in ((cfg['fir_collection'],cfg['nearline_root']),(cfg['rc2_collection'],cfg['rc2_alignment_root'])):
        reply=client.call('stat',endpoint+':'+path)
        if reply.get('type')!='dir':raise ValueError('Transfer root is unavailable: '+path)
    return dict(status='READY',globus=shutil.which(cli),globus_timeout_seconds=client.timeout,transfer_roots_accessible=True)


def manifest(run): return read(Path(run)/'package/case_manifest.json')

def resolve_case(case,cfg):
    matches=set()
    for path in (Path(cfg['project_root'])/'file_manifests').glob('*/case_manifest.json'):
        record=read(path)
        if record.get('case_id','').upper()==case.upper():
            run=Path(record['run_directory'])
            if (run/'package/case_manifest.json').is_file():matches.add(str(run))
    return unique(sorted(matches),'analysis directory for '+case)

def state(run): return Path(run)/'state/data_management'
def unique(paths, label):
    paths=list(paths)
    if len(paths)!=1:raise ValueError('Expected one '+label+': '+str(paths))
    return paths[0]

def alignment(run, lib, case):
    folder=Path(run)/'results'/case/'alignments'/lib['sample_submitter_id']
    bam=unique(folder.glob('*.bam'),'published BAM for '+lib['sample_submitter_id'])
    bai=unique([p for p in (Path(str(bam)+'.bai'),bam.with_suffix('.bai')) if p.is_file()],'BAM index')
    if any(p.is_symlink() or not p.is_file() or p.stat().st_size==0 for p in (bam,bai)):
        raise ValueError('Checkpoint alignments must be independent published regular files')
    return bam,bai

def checkpoint(run, cfg):
    run=Path(run).resolve();case=manifest(run);rows=[];alns=[]
    for kind,lib in case['runnable_libraries'].items():
        bam,bai=alignment(run,lib,case['case_id']);sid=lib['sample_submitter_id']
        base=dict(group_id=case['case_id'],subject_id=case['case_id'],sample_id=sid,
                  sample_type='tumor' if kind=='rna' else kind,sequence_type='rna' if kind=='rna' else 'dna',info='')
        if kind=='rna':
            rows.extend([dict(base,filetype='bam',filepath=str(bam)),dict(base,filetype='bai',filepath=str(bai))])
        else:
            for suffix in ('redux.bqr.tsv','redux.jitter_params.tsv','redux.ms_table.tsv.gz','redux.duplicate_freq.tsv'):
                if not (bam.parent/(sid+'.'+suffix)).is_file():raise ValueError('Missing REDUX restart sidecar: '+sid+'.'+suffix)
            rows.append(dict(base,filetype='redux_dir',filepath=str(bam.parent)))
            metrics=run/'results'/case['case_id']/'bamtools'/sid
            if not (metrics/(sid+'.bam_metric.flag_counts.tsv')).is_file():raise ValueError('Missing published BAMTOOLS metrics')
            rows.append(dict(base,filetype='bamtools_dir',filepath=str(metrics)))
        acquisitions={f['run_id'] for f in case['files'] if f['sample_id']==sid}
        if len(acquisitions)!=1:raise ValueError('A combined multi-run alignment needs an explicit return mapping: '+sid)
        alns.append(dict(sample_id=sid,kind=kind,acquisition_run_id=next(iter(acquisitions)),bam=str(bam),bai=str(bai)))
    dest=state(run);dest.mkdir(parents=True,exist_ok=True)
    with (dest/'restart.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['group_id','subject_id','sample_id','sample_type','sequence_type','filetype','info','filepath']);w.writeheader();w.writerows(rows)
    result=dict(version=VERSION,case_id=case['case_id'],analysis_id=case['analysis_id'],run_directory=str(run),
                status='ALIGNMENT_CHECKPOINT',alignments=alns,restart_samplesheet=str(dest/'restart.csv'),recorded_at=now())
    save(dest/'checkpoint.json',result);return result


def unlink_files(paths, journal, apply):
    removed=0;total=0
    journal=Path(journal)
    if apply:journal.parent.mkdir(parents=True,exist_ok=True)
    for path in dict.fromkeys(Path(p) for p in paths):
        if not path.exists():continue
        if path.is_symlink() or not path.is_file():raise ValueError('Refuse nonregular deletion: '+str(path))
        size=path.stat().st_size;total+=size
        if apply:
            with journal.open('a') as f:
                f.write(json.dumps(dict(path=str(path),bytes=size,action='unlink',recorded_at=now()))+'\n');f.flush();os.fsync(f.fileno())
            path.unlink();removed+=1
    return dict(files=removed if apply else len(paths),logical_bytes=total,apply=apply)


def work_bulk(work, retained):
    protected={p.resolve() for p in retained if p.is_file()}
    found=[]
    for folder,dirs,files in os.walk(work,followlinks=False):
        dirs[:]=[d for d in dirs if not (Path(folder)/d).is_symlink()]
        for name in files:
            p=Path(folder)/name
            if p.is_symlink() or p.resolve() in protected or name.startswith('.command') or name in ('versions.yml','.exitcode'):continue
            if p.is_file() and (p.stat().st_size>=1024**2 or name.endswith(('.bam','.bai','.cram','.fastq.gz','.fq.gz'))):found.append(p)
    return found


def consumed_fastqs(run,cfg):
    case=manifest(run)
    # The generated SSOT identifies exact processing replicas. Owner confirms
    # the originals exist elsewhere: no NAS probe, tape recall or content hash.
    fastqs=[inside(f['destination'],Path(cfg['scratch_root'])/'fastq') for f in case['files']]
    for other in (Path(cfg['project_root'])/'file_manifests').glob('*/case_manifest.json'):
        m=read(other)
        if m['analysis_id']==case['analysis_id']:continue
        if not set(fastqs)&{Path(x['destination']).resolve() for x in m.get('files',[])}:continue
        head=Path(m['run_directory'])/'state/head_job.txt'
        if head.exists():
            job=head.read_text().strip()
            if subprocess.check_output(['squeue','-h','-j',job,'-o','%i'],text=True).strip():
                raise ValueError('Shared FASTQ still enrolled in another active/pending analysis: '+m['analysis_id'])
    return fastqs


def retire_inputs(run,cfg,apply=False):
    """Historical native-complete analyses: preserve outputs, retire raw replicas.

    No new metric calculation, raw-source search, BAM change or work cleanup.
    """
    run=Path(run).resolve();inside(run,Path(cfg['scratch_root'])/'analysis')
    receipt=read(run/'state/native_workflow_completed.json')
    if receipt.get('status')!='COMPLETED' or receipt.get('native_exit')!=0:
        raise ValueError('Native completion is required before retiring its inputs')
    require_rna_qc(run,cfg)
    jobs={p.read_text().strip() for p in [run/'state/head_job.txt',*run.glob('extensions/recovery/*/*/state/head_job.txt')] if p.is_file()}
    live=set(subprocess.check_output(['squeue','-h','-u',os.environ.get('USER','ghaedi'),'-o','%i'],text=True).split())
    if jobs & live:raise ValueError('An original/recovery controller is still active')
    paths=consumed_fastqs(run,cfg)
    if not apply:return unlink_files(paths,Path('/unused'),False)
    retained=Path(retain_compact(run,cfg))
    result=unlink_files(paths,retained/'state/data_management/input_cleanup.jsonl',True)
    save(state(run)/'inputs_retired.json',dict(result,retained=str(retained),recorded_at=now()))
    save(retained/'state/data_management/inputs_retired.json',read(state(run)/'inputs_retired.json'))
    return result


def retained_directory(run,cfg):
    run=Path(run);m=manifest(run)
    if not cfg.get('deliverables_root'):return output_root(cfg)/'retained'/m['analysis_id']
    root=inside(cfg['deliverables_root'],output_root(cfg))
    tumor=m['runnable_libraries']['tumor']['sample_submitter_id']
    runs={f['run_id'] for f in m['files'] if f['sample_id']==tumor}
    if len(runs)!=1:raise ValueError('Deliverables need one explicit tumour acquisition run')
    execution='WiGiTS_'+run.parent.name+'_'+m['analysis_id']
    return inside(root/execution/next(iter(runs))/m['case_id'],root)


def require_rna_qc(run,cfg):
    if cfg.get('require_rna_qc') and 'rna' in manifest(run)['runnable_libraries']:
        receipt=state(run)/'rna_qc_retained.json'
        if not receipt.is_file() or read(receipt).get('status')!='COMPLETE':
            raise ValueError('RNA laboratory metrics must be retained before raw/BAM cleanup')
        required=cfg.get('rna_qc',{}).get('rseqc_modules',[])
        if cfg.get('rna_qc',{}).get('rseqc_enabled',True) and not set(required).issubset(read(receipt).get('rseqc_modules',[])):
            raise ValueError('Configured RSeQC metrics must be retained before raw/BAM cleanup')


def early_cleanup(run,cfg,apply=False):
    run=Path(run).resolve();inside(run,Path(cfg['scratch_root'])/'analysis')
    require_rna_qc(run,cfg)
    cp=read(state(run)/'checkpoint.json');case=manifest(run)
    qc=read(qc_record(cfg,'analyses',case['analysis_id']))
    if qc['status']!='COMPLETE' or qc['analysis_id']!=case['analysis_id']:raise ValueError('Per-case metrics are not retained')
    if not (state(run)/'alignment_completed.json').is_file():raise ValueError('Alignment stage has not finished')
    fastqs=consumed_fastqs(run,cfg)
    # Phase one is a closed native execution. No task in it remains a reader.
    retained=list((run/'results').rglob('*'))
    paths=[*fastqs,*work_bulk(run/'stages/alignment/work',retained),*work_bulk(run/'stages/lab_qc/work',retained)]
    result=unlink_files(paths,state(run)/'cleanup.jsonl',apply)
    if apply:save(state(run)/'early_cleanup.json',dict(result,checkpoint=cp['restart_samplesheet'],recorded_at=now()))
    return result


def retain_compact(run,cfg):
    run=Path(run);m=manifest(run);dest=retained_directory(run,cfg)
    for name in ('results','package','logs','state','extensions','stages'):
        source=run/name
        if not source.is_dir():continue
        # Keep the entire compact result set, not a report-only whitelist. Large
        # alignment files have their own explicit nearline/RC2 custody route.
        def omit(folder,names):return [n for n in names if n in ('work','.nextflow') or ((Path(folder)/n).is_symlink() and (Path(folder)/n).is_dir()) or n.endswith(('.bam','.bai','.cram','.crai'))]
        copy_project_tree(source,dest/name,output_root(cfg),ignore=omit)
    return str(dest)


class Globus:
    def __init__(self,executable='globus',timeout=300,transfer_timeout=23*3600):
        self.executable=executable;self.timeout=int(timeout);self.transfer_timeout=int(transfer_timeout)
        if self.timeout<=0:raise ValueError('globus_timeout_seconds must be positive')
        if self.transfer_timeout<=0:raise ValueError('globus_transfer_timeout_seconds must be positive')
    def call(self,*args):
        try:
            p=subprocess.run([self.executable,*map(str,args),'--format','json'],text=True,capture_output=True,check=True,timeout=self.timeout,env=transfer_environment())
        except subprocess.TimeoutExpired as error:
            raise ValueError(f'Globus CLI did not answer within {self.timeout} seconds; the worker policy globus_timeout_seconds controls this limit. Credentials were not changed.') from error
        return json.loads(p.stdout)
    def task(self,task):return self.call('task','show',task)
    def access_preflight(self,source_endpoint,destination_endpoint,destinations,records,user='hghaedi',groups=('hghaedi',),probe_timeout=600):
        """Check every replacement target, then test the actual endpoint user
        with zero-byte copies. Never open/overwrite a genomic destination.
        """
        records=Path(records);records.mkdir(parents=True,exist_ok=True)
        cache={}
        def listing(path):
            if path not in cache:
                cache[path]=self.call('ls',destination_endpoint+':'+path)['DATA']
            return cache[path]
        def entry(path,missing=False):
            path=Path(path);found=[r for r in listing(str(path.parent)) if r['name']==path.name]
            if not found and missing:return None
            if len(found)!=1:raise ValueError('Cannot identify RC2 access target: '+str(path))
            return found[0]
        def allowed(info,bits):
            raw=info.get('permissions','')
            try:mode=int(raw,8)
            except (ValueError,TypeError):raise ValueError('Unrecognized RC2 permission metadata; access not assumed')
            shift=6 if info.get('user')==user else 3 if info.get('group') in groups else 0
            return (mode>>shift)&bits==bits
        errors=[];parents=sorted({str(Path(p).parent) for p in destinations})
        for parent in parents:
            info=entry(parent)
            if info.get('type')!='dir' or info.get('link_target') or not allowed(info,3):
                errors.append(parent+': directory is not writable/searchable as '+user)
        for path in destinations:
            info=entry(path,True)
            if info and (info.get('type')!='file' or info.get('link_target') or not allowed(info,2)):
                errors.append(str(path)+': existing file is not writable as '+user)
        if errors:raise ValueError('RC2 destination preflight failed before BAM transfer; apply the shared RC2 access policy:\n'+'\n'.join(errors))
        probe_root=records/uuid.uuid4().hex;probe_root.mkdir()
        source=probe_root/'probe.empty';source.touch()
        targets=[str(Path(parent)/('.mohccn-return-write-probe-'+probe_root.name)) for parent in parents]
        if not 0<int(probe_timeout)<=3600:raise ValueError('RC2 write-probe timeout must be 1..3600 seconds')
        previous_timeout=self.transfer_timeout
        try:
            self.transfer_timeout=min(previous_timeout,int(probe_timeout))
            task=self.transfer(probe_root/'probe_task.json',source_endpoint,destination_endpoint,[(str(source),p) for p in targets])
            self.wait(task,probe_root/'probe_status.json')
        finally:self.transfer_timeout=previous_timeout
        for path in targets:
            observed=self.call('stat',destination_endpoint+':'+path)
            if observed.get('type')!='file' or observed.get('size')!=0:
                raise ValueError('Write-probe identity changed; no remote file removed')
            self.call('rm',destination_endpoint+':'+path)
        result=dict(status='READY',user=user,groups=list(groups),destinations=list(map(str,destinations)),probe_task=task,recorded_at=now())
        save(records/'latest.json',result)
        return result
    def transfer(self,receipt,source,destination,items,retry_failed=False):
        receipt=Path(receipt)
        request=receipt.with_suffix('.request.json')
        if receipt.exists():
            task=read(receipt)['task_id'];result=self.task(task)
            if result['status'] in ('ACTIVE','INACTIVE','SUCCEEDED'):
                print(f'Reusing Globus task {task}: {result["status"]}',flush=True)
                return task
            if result['status'] not in ('FAILED','CANCELED'):
                raise ValueError('Unknown saved transfer status; copies retained: '+task)
            if not retry_failed:
                raise ValueError(f'Saved transfer {task} is {result["status"]}; after correcting the cause use --return-only --retry-failed. Copies retained.')
            # Keep the original request/submission ID and terminal status. Remove
            # request before receipt: an interrupted retry must never repost the
            # failed attempt's submission ID. The outer transfer lock serializes.
            history=receipt.parent/'attempts'/receipt.stem/task
            history.mkdir(parents=True,exist_ok=True)
            for previous in (receipt,request,receipt.with_name(receipt.stem.replace('_task','_status')+'.json')):
                if previous.is_file() and not (history/previous.name).exists():
                    shutil.copy2(previous,history/previous.name)
            save(history/'terminal_status.json',result)
            request.unlink(missing_ok=True);receipt.unlink()
            print(f'Retrying terminal Globus task {task}; previous attempt retained in {history}',flush=True)
        if not request.exists():
            save(request,dict(DATA_TYPE='transfer',submission_id=self.call('api','transfer','GET','/submission_id')['value'],
                source_endpoint=source,destination_endpoint=destination,verify_checksum=True,
                deadline=(datetime.now(timezone.utc)+timedelta(seconds=self.transfer_timeout)).isoformat(),
                DATA=[dict(DATA_TYPE='transfer_item',source_path=a,destination_path=b,recursive=False) for a,b in items]))
        task=self.call('api','transfer','POST','/transfer','--body-file',request)['task_id']
        print(f'Submitted Globus task {task}: {source} -> {destination}',flush=True)
        save(receipt,dict(task_id=task));return task
    def wait(self,task,receipt):
        stop=time.monotonic()+self.transfer_timeout;previous=None
        while True:
            result=self.task(task);save(receipt,result)
            progress=tuple(result.get(k) for k in ('status','nice_status','files_transferred','bytes_transferred','faults'))
            if progress!=previous:
                print(f'Globus {task}: status={progress[0]} detail={progress[1]} files={progress[2]} bytes={progress[3]} faults={progress[4]}',flush=True)
                previous=progress
            if result['status']=='SUCCEEDED':return result
            if result['status'] not in ('ACTIVE','INACTIVE'):
                raise ValueError(f'Transfer {task} ended {result["status"]}; copies retained. See {receipt}')
            reason=None
            if result.get('nice_status')=='PERMISSION_DENIED':
                try:
                    events=self.call('api','transfer','GET',f'/task/{task}/event_list?filter=is_error:1&limit=1')
                    save(Path(receipt).with_suffix('.events.json'),events)
                except (ValueError,subprocess.CalledProcessError) as error:
                    print(f'Could not retrieve task event details: {error}',file=sys.stderr,flush=True)
                reason=f'PERMISSION_DENIED: fix destination/source access before retry; task {task}; see {receipt} and event receipt'
            elif time.monotonic()>=stop:
                reason=f'Transfer wait exceeded globus_transfer_timeout_seconds={self.transfer_timeout}; task {task}'
            if reason:
                print(reason+'; canceling this transfer only; copies retained',file=sys.stderr,flush=True)
                self.call('task','cancel',task)
                raise ValueError(reason+'; cancellation requested, copies retained. Retry only after the saved task is terminal.')
            time.sleep(30)
    def mkdir(self,endpoint,path):
        # Only examine missing parents; do not probe unrelated filesystem roots.
        p=Path(path);reply=self.call('stat',endpoint+':'+str(p))
        if reply.get('code')=='NotFound':
            if p.parent==p:raise ValueError('Missing transfer root: '+str(p))
            self.mkdir(endpoint,str(p.parent));self.call('mkdir',endpoint+':'+str(p))
        elif reply.get('type')!='dir':raise ValueError('Transfer destination component is not a directory: '+str(p))


def transfer_plan(run,cfg):
    run=Path(run).resolve();inside(run,Path(cfg['scratch_root'])/'analysis')
    m=manifest(run);cp=read(state(run)/'checkpoint.json');rows=[]
    for aln in cp['alignments']:
        sid=aln['sample_id'];seqrun=aln['acquisition_run_id']
        for kind in ('bam','bai'):
            source=aln[kind];filename=sid+'.analysis_ready.bam'+('.bai' if kind=='bai' else '')
            near=str(Path(cfg['nearline_root'])/m['analysis_id']/seqrun/sid/filename)
            dest=str(Path(cfg['rc2_alignment_root'])/seqrun/sid/filename)
            rows.append(dict(source=source,nearline=near,destination=dest,bytes=Path(source).stat().st_size if Path(source).exists() else None))
    return rows


def transfer(run,cfg,apply=False,client=None,stage_only=False,return_only=False,retry_failed=False):
    run=Path(run).resolve();st=state(run);st.mkdir(parents=True,exist_ok=True)
    plan=st/'return_plan.json'
    if return_only and not plan.is_file():raise ValueError('Return-only requires the saved return_plan.json')
    rows=read(plan) if plan.exists() else transfer_plan(run,cfg)
    for row in rows:
        inside(row['source'],run/'results')
        inside(row['nearline'],cfg['nearline_root'])
        inside(row['destination'],cfg['rc2_alignment_root'])
    if not apply:return rows
    if not plan.exists():save(plan,rows)
    if not (st/'analysis_completed.json').is_file():raise ValueError('Selected native and optional readers have not completed')
    require_rna_qc(run,cfg)
    if not cfg.get('replace_rc2_alignments',False):raise ValueError('Explicit existing-NAS replacement policy is required')
    client=client or Globus(cfg.get('globus','globus'),timeout=cfg.get('globus_timeout_seconds',300),transfer_timeout=cfg.get('globus_transfer_timeout_seconds',23*3600))
    with (st/'.transfer.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (st/'returned.json').exists():return read(st/'returned.json')
        if return_only:
            staged=read(st/'nearline_staged.json');saved=read(st/'nearline_task.json')
            if staged.get('status')!='STAGED' or staged.get('task_id')!=saved.get('task_id'):
                raise ValueError('Return-only requires matching successful nearline staging receipts')
            retained=str(retained_directory(run,cfg))
            print('Return-only: reusing completed nearline staging; no analysis, QC or scratch cleanup',flush=True)
        else:
            retained=retain_compact(run,cfg)
            for row in rows:client.mkdir(cfg['fir_collection'],str(Path(row['nearline']).parent))
            task=client.transfer(st/'nearline_task.json',cfg['fir_collection'],cfg['fir_collection'],[(r['source'],r['nearline']) for r in rows])
            client.wait(task,st/'nearline_status.json')
            save(st/'nearline_staged.json',dict(status='STAGED',task_id=task,recorded_at=now()))
        # Only after successful full BAM/index transfer; no tape-wait requirement
        # for this owner-authorized temporary relay use.
        if not return_only:unlink_files([Path(r['source']) for r in rows],st/'cleanup.jsonl',True)
        # Retain final outputs and logs before retiring completed downstream work.
        if not return_only:
            protected=[*list((run/'results').rglob('*')),*list((run/'extensions/results').rglob('*'))]
            bulk=work_bulk(run/'work',protected)+work_bulk(run/'extensions/work',protected)
            for work in run.glob('stages/*/work'):
                bulk+=work_bulk(work,protected)
            for work in run.glob('extensions/recovery/*/*/work'):
                bulk+=work_bulk(work,[*protected,*work.parent.glob('results/**/*')])
            unlink_files(bulk,st/'cleanup.jsonl',True)
        if stage_only:return read(st/'nearline_staged.json')
        for row in rows:client.mkdir(cfg['rc2_collection'],str(Path(row['destination']).parent))
        saved_task=read(st/'rc2_task.json')['task_id'] if (st/'rc2_task.json').exists() else None
        saved_status=client.task(saved_task)['status'] if saved_task else None
        if saved_status not in ('ACTIVE','INACTIVE','SUCCEEDED'):
            client.access_preflight(cfg['fir_collection'],cfg['rc2_collection'],[r['destination'] for r in rows],st/'rc2_access_preflight',probe_timeout=cfg.get('rc2_write_probe_timeout_seconds',600))
        options=dict(retry_failed=True) if retry_failed else {}
        task=client.transfer(st/'rc2_task.json',cfg['fir_collection'],cfg['rc2_collection'],[(r['nearline'],r['destination']) for r in rows],**options)
        client.wait(task,st/'rc2_status.json')
        # Entire explicit pair set succeeded. Never delete on submission alone.
        for row in rows:
            remote=cfg['fir_collection']+':'+row['nearline']
            if client.call('stat',remote).get('type')=='file':client.call('rm',remote)
        result=dict(status='RETURNED',rows=rows,retained=retained,rc2_task=task,recorded_at=now())
        save(st/'returned.json',result);save(Path(retained)/'state/data_management/returned.json',result)
        return result


def login_only():
    if os.environ.get('SLURM_JOB_ID'):
        raise ValueError('Globus coordination must start on the login node, outside Slurm; use the login/nohup storage entry')


def request_stage(run):
    run=Path(run);st=state(run)
    receipt=st/'stage_request.json'
    if not receipt.exists():save(receipt,dict(status='REQUESTED',recorded_at=now()))
    return read(receipt)


def wait_stage(run):
    st=state(run);startup_deadline=time.monotonic()+60
    while True:
        for name in ('stage_released.json','returned.json'):
            if (st/name).is_file():return read(st/name)
        path=st/'login_controller.json'
        if not path.exists():
            if time.monotonic()>=startup_deadline:
                raise ValueError('No login storage controller; start the maintained --watch entry on a login node, then resume storage only')
            time.sleep(1);continue
        controller=read(path)
        if controller.get('status') in ('FAILED','COMPLETED'):
            raise ValueError('Scratch staging did not complete: '+controller.get('error','login controller ended')+'; see '+controller['log'])
        time.sleep(30)


def start_controller(run,cfg,policy,mode='archive',retry_failed=False,analysis_job=None):
    login_only();run=Path(run).resolve();inside(run,Path(cfg['scratch_root'])/'analysis')
    st=state(run);st.mkdir(parents=True,exist_ok=True);(run/'logs').mkdir(exist_ok=True)
    if (st/'returned.json').is_file():return read(st/'returned.json')
    with (st/'.login_start.lock').open('a') as start_lock:
        fcntl.flock(start_lock,fcntl.LOCK_EX)
        with (st/'.login_controller.lock').open('a') as active:
            try:fcntl.flock(active,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return read(st/'login_controller.json')
        log=run/'logs'/('storage-login-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.log')
        command=['nohup',sys.executable,str(HERE/'fir_data_management.py'),'serve',
                 '--run-dir',str(run),'--config',str(Path(policy).resolve()),'--mode',mode,'--log',str(log)]
        if retry_failed:command.append('--retry-failed')
        if analysis_job:command+=['--analysis-job',str(analysis_job)]
        env=transfer_environment();env['PYTHONUNBUFFERED']='1';env.pop('SBATCH_DEPENDENCY',None)
        with log.open('a') as stream:
            process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,
                                     start_new_session=True,close_fds=True,env=env)
        _CONTROLLERS[:]=[child for child in _CONTROLLERS if child.poll() is None]
        _CONTROLLERS.append(process)
        # Wait only for startup acknowledgment, never for analysis or transfer.
        for _ in range(150):
            path=st/'login_controller.json'
            if path.is_file():
                result=read(path)
                if result.get('pid')==process.pid:return result
            if process.poll() is not None:raise ValueError('Login controller could not start; see '+str(log))
            time.sleep(.1)
        raise ValueError('Login controller startup is unconfirmed; inspect '+str(log)+' before retrying')


def serve_controller(run,cfg,mode='archive',retry_failed=False,analysis_job=None,log=None):
    login_only();run=Path(run).resolve();st=state(run)
    inside(run,Path(cfg['scratch_root'])/'analysis');st.mkdir(parents=True,exist_ok=True)
    record=dict(status='RUNNING',phase='WAITING' if mode=='watch' else mode,mode=mode,
                pid=os.getpid(),host=socket.gethostname(),started_at=now(),log=str(log))
    with (st/'.login_controller.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def update(**values):
            record.update(values,updated_at=now());save(st/'login_controller.json',record)
        update()
        try:
            if mode=='watch':
                print('Waiting for the analysis stage request; Globus stays on the login node',flush=True)
                while not (st/'stage_request.json').is_file():
                    if analysis_job:
                        try:
                            p=subprocess.run(['sacct','-n','-X','-j',str(analysis_job),'--format=State','-P'],
                                             capture_output=True,text=True,timeout=30)
                        except (OSError,subprocess.TimeoutExpired):
                            p=None  # A temporary accounting outage is not an analysis failure.
                        if p is not None and p.returncode==0:
                            states=[line.split('|')[0].split()[0].split('+')[0] for line in p.stdout.splitlines() if line.strip()]
                            if any(s in ('COMPLETED','FAILED','CANCELLED','TIMEOUT','OUT_OF_MEMORY','NODE_FAIL','PREEMPTED') for s in states):
                                raise ValueError('Analysis head ended before storage readiness; no transfer or cleanup started')
                    else:
                        ended=run/'state/controller_login_exit.txt'
                        if ended.is_file() and ended.stat().st_mtime>=datetime.fromisoformat(record['started_at']).timestamp() and ended.read_text().strip()!='0':
                            raise ValueError('Login analysis head ended before storage readiness; no transfer or cleanup started')
                    update();time.sleep(30)
            if mode!='return-only':
                update(phase='STAGING')
                result=transfer(run,cfg,True,stage_only=True)
                save(st/'stage_released.json',dict(result,status='RELEASED',recorded_at=now()))
            update(phase='RETURNING')
            result=transfer(run,cfg,True,return_only=True,retry_failed=retry_failed)
            update(status='COMPLETED',phase='RETURNED',exit_code=0)
            return result
        except Exception as error:
            update(status='FAILED',error=str(error),exit_code=2)
            raise


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['preflight','resolve-case','checkpoint','early-cleanup','retire-inputs','stage','transfer','retain','start','serve','request-stage','wait-stage'])
    p.add_argument('--run-dir',type=Path);p.add_argument('--case');p.add_argument('--config',required=True);p.add_argument('--apply',action='store_true')
    p.add_argument('--return-only',action='store_true',help='Reuse successful nearline staging; skip analysis/QC/scratch cleanup')
    p.add_argument('--retry-failed',action='store_true',help='Archive a terminal failed RC2 task and submit a new attempt')
    p.add_argument('--mode',choices=['watch','archive','return-only'],default='archive')
    p.add_argument('--analysis-job');p.add_argument('--log')
    a=p.parse_args();cfg=config(a.config)
    if a.return_only and a.action!='transfer':p.error('--return-only requires transfer action')
    if a.retry_failed and a.action not in ('transfer','start','serve'):p.error('--retry-failed requires transfer/start/serve')
    if a.action in ('preflight','stage','transfer','start','serve'):login_only()
    if a.case and a.run_dir:p.error('Choose --case or --run-dir')
    if a.case:a.run_dir=Path(resolve_case(a.case,cfg))
    if a.action!='preflight' and a.run_dir is None:p.error('--case or --run-dir is required for this action')
    if a.action=='start':result=start_controller(a.run_dir,cfg,a.config,a.mode,a.retry_failed,a.analysis_job)
    elif a.action=='serve':result=serve_controller(a.run_dir,cfg,a.mode,a.retry_failed,a.analysis_job,a.log)
    elif a.action=='request-stage':result=request_stage(a.run_dir)
    elif a.action=='wait-stage':result=wait_stage(a.run_dir)
    elif a.action=='preflight':result=preflight(cfg)
    elif a.action=='resolve-case':result=dict(run_directory=str(a.run_dir))
    elif a.action=='checkpoint':result=checkpoint(a.run_dir,cfg)
    elif a.action=='early-cleanup':result=early_cleanup(a.run_dir,cfg,a.apply)
    elif a.action=='retire-inputs':result=retire_inputs(a.run_dir,cfg,a.apply)
    elif a.action in ('stage','transfer'):result=transfer(a.run_dir,cfg,a.apply,stage_only=a.action=='stage',return_only=a.return_only,retry_failed=a.retry_failed)
    else:result=retain_compact(a.run_dir,cfg)
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    try:main()
    except (ValueError,OSError,subprocess.CalledProcessError) as error:
        print(str(error),file=sys.stderr);raise SystemExit(2)
