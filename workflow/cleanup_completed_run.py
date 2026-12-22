#!/usr/bin/env python3
"""Release reproducible bulk files after a completed native run.

Keep all published results (including final alignments), source manifests,
logs and commands. Save non-alignment results to the explicit release directory.
Only named restored inputs/archives and large intermediate BAM/CRAM/FASTQ files
inside this run are eligible. Nearline custody stays in the input plan/receipts.
No data hashing, archive recall or deletion outside the named run is performed.
"""
import argparse
import csv
import fcntl
import getpass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess

VERSION = '0.2.0'


def ensure_idle(root, controller_job=None):
    head=(root/'state/head_job.txt').read_text().strip()
    if not head.isdecimal():
        raise ValueError('Literal recorded controller job is required')
    if controller_job and (str(controller_job)!=head or os.environ.get('SLURM_JOB_ID')!=head):
        raise ValueError('Cleanup hook must be its own recorded Slurm controller')
    output=subprocess.check_output(['squeue','--noheader','-u',getpass.getuser(),
                                   '--format','%i|%T|%Z'],text=True)
    for line in output.splitlines():
        parts=line.strip().split('|',2)
        if len(parts)!=3:raise ValueError('Cannot safely parse active queue')
        job,state,work=[p.strip() for p in parts]
        if controller_job and job==head:continue
        if job==head or (work not in ('','N/A','(null)') and Path(work).resolve().is_relative_to(root)):
            raise ValueError('Active case job blocks intermediate cleanup: '+job)


def alignment_intermediates(root, apply=False, image=None, held=False, controller_job=None):
    """Narval completed-native checkpoint; never retire inputs or final products.

    Successful native tasks only. Frozen trace hashes identify bounded work
    folders; no recursive large-file sweep, no linked directories followed.
    Whole-native cache retirement is explicit; optional-only entries still work.
    """
    from fir_data_management import read, save, checkpoint, now
    root = Path(root).resolve(strict=True)
    if held:
        raise ValueError('Held cases cannot retire intermediates')
    case = read(root/'package/case_manifest.json')
    if (root/'work').is_symlink():
        raise ValueError('Linked work root')
    if Path(case['run_directory']).resolve() != root:
        raise ValueError('Manifest names another run')
    if case.get('policy_hold') or case.get('hold'):
        raise ValueError('Held cases cannot retire intermediates')
    record = read(root/'state/native_workflow_completed.json')
    if record.get('status') != 'COMPLETED' or record.get('native_exit') != 0 or record.get('run_id') != case['analysis_id']:
        raise ValueError('Native completion is required')
    if (root/'package/optional_extensions.json').exists():
        records = read(root/'extensions/state/status.json')['cases']
        selected = [r for r in records if r['case_id'] == case['case_id']]
        if len(selected) != 1 or any(selected[0][k]['status'] not in
                {'COMPLETED', 'NOT_SELECTED', 'NOT_ELIGIBLE', 'NOT_APPLICABLE'}
                for k in ('blood_ch', 'rna_neoantigens')):
            raise ValueError('Selected optional work is incomplete; keep intermediates')
    # Checkpoint validates independent regular BAM/index copies plus REDUX and
    # BAMTOOLS restart sidecars for every declared library. No return dependency.
    cp = checkpoint(root, {}) if apply else None
    from fir_data_management import alignment
    retained = [p for lib in case['runnable_libraries'].values()
                for p in alignment(root, lib, case['case_id'])]
    protected = {(p.stat().st_dev, p.stat().st_ino) for p in retained}
    found = {}
    traces = sorted((root/'results/pipeline_info').glob('execution_trace_*.txt'))
    if not traces:
        raise ValueError('Native execution trace is required')
    for trace in traces:
        for row in csv.DictReader(trace.read_text().splitlines(), delimiter='\t'):
            if row.get('status') not in ('COMPLETED', 'CACHED') or row.get('exit') != '0':
                continue
            name = row.get('name', '')
            star = ':READ_ALIGNMENT_RNA:STAR_ALIGN ' in name
            bwa = ':READ_ALIGNMENT_DNA:BWAMEM2_ALIGN ' in name
            if not (star or bwa):
                continue
            import re
            h = row.get('hash', '')
            if not re.fullmatch(r'[0-9a-f]{2}/[0-9a-f]{6,}', h):
                raise ValueError('Unsafe native trace hash')
            a, b = h.split('/')
            parent = root/'work'/a
            if parent.is_symlink():
                raise ValueError('Linked work boundary')
            matches = list(parent.glob(b+'*'))
            if len(matches) != 1 or matches[0].is_symlink() or not matches[0].is_dir():
                raise ValueError('Ambiguous or linked native work directory')
            work = matches[0]
            if (work/'.exitcode').read_text().strip() != '0':
                raise ValueError('Producer task did not complete')
            candidates = [work/'Aligned.out.bam'] if star else list(work.glob('*.bam'))
            if bwa:
                candidates += list(work.glob('*.bam.bai')) + list(work.glob('*.bai'))
            for p in candidates:
                if not p.exists() or p.is_symlink():
                    continue
                item = identity(p)
                if (item['device'], item['inode']) in protected or item['links'] != 1:
                    continue
                found[str(p)] = item
    plan = dict(version=VERSION,run_directory=str(root),case_id=case['case_id'],
                created_at=now(),files=list(found.values()),retained=[identity(p) for p in retained])
    if not apply:
        return plan
    ensure_idle(root,controller_job)
    if not image or not Path(image).is_file():
        raise ValueError('Pinned SAMtools image is required for final-BAM quickcheck')
    # Read only headers/end markers, not a second full BAM scan.
    binds=','.join(p for p in ('/home','/project','/scratch','/global') if Path(p).is_dir())
    subprocess.run(['apptainer', 'exec', '--bind', binds, str(image),
                    'samtools', 'quickcheck', '-v', *[str(p) for p in retained if p.suffix=='.bam']],check=True)
    folder=root/'state/intermediate_cleanup';folder.mkdir(exist_ok=True)
    with (folder/'cleanup.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        # Recheck every identity before writing the durable retirement boundary.
        for item in plan['files'] + plan['retained']:
            observed=identity(Path(item['path']))
            if any(observed[k]!=item[k] for k in ('bytes','device','inode','mtime_ns','links')):
                raise ValueError('File changed since cleanup planning')
        save(folder/'plan.json',plan)
        save(root/'state/retired_work_intermediates.json',dict(status='RETIRING',
             scope='STAR and BWA alignment intermediates only',checkpoint=cp,
             recorded_at=now(),native_resume='Use final-product checkpoint; raw-cache resume prohibited'))
        with (folder/'journal.jsonl').open('a') as journal:
            for item in plan['files']:
                p=Path(item['path'])
                observed=identity(p)
                if any(observed[k]!=item[k] for k in ('bytes','device','inode','mtime_ns','links')):
                    raise ValueError('File changed during cleanup')
                journal.write(json.dumps(dict(action='unlink_intent',**item))+'\n');journal.flush();os.fsync(journal.fileno())
                p.unlink()
                journal.write(json.dumps(dict(action='unlinked',path=str(p),recorded_at=now()))+'\n');journal.flush();os.fsync(journal.fileno())
        result=dict(status='COMPLETE',files=len(plan['files']),logical_bytes=sum(x['bytes'] for x in plan['files']),checkpoint=cp,recorded_at=now())
        save(folder/'complete.json',result)
        save(root/'state/retired_work_intermediates.json',dict(result,scope='STAR and BWA alignment intermediates only'))
        return result


def completed(job):
    reply = subprocess.run(['sacct', '-n', '-X', '-j', str(job), '--format=State,ExitCode', '-P'],
                           check=True, text=True, capture_output=True)
    rows = [line.split('|') for line in reply.stdout.splitlines() if line.strip()]
    if len(rows) != 1 or rows[0][:2] != ['COMPLETED', '0:0']:
        raise ValueError('Native head has not completed successfully: ' + str(job))


def identity(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('Expected a regular bulk file: ' + str(path))
    return dict(path=str(path), bytes=info.st_size, device=info.st_dev, inode=info.st_ino,
                mtime_ns=info.st_mtime_ns, allocated_bytes=info.st_blocks * 512, links=info.st_nlink)


def candidates(root, inputs):
    """Return explicit paths, with no symlink traversal into other runs."""
    found = {}
    for library in inputs['libraries']:
        receipt = json.loads(Path(library['receipt']).read_text())
        if receipt['status'] != 'complete':
            raise ValueError('Restoration is incomplete')
        paths = [(Path(library['archive']), None)]
        paths += [(Path(row['path']), row['bytes']) for row in receipt['files']]
        for path, expected in paths:
            if not path.exists():
                continue
            if not path.is_relative_to(root / 'inputs'):
                raise ValueError('Input outside the selected run: ' + str(path))
            row = identity(path)
            if expected is not None and row['bytes'] != expected:
                raise ValueError('Restored input size changed: ' + str(path))
            found[str(path)] = {**row, 'reason': 'restored_input_with_retained_nearline_archive'}
    for directory, dirs, files in os.walk(root / 'work', followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(directory) / name).is_symlink()]
        for name in files:
            path = Path(directory) / name
            if path.is_symlink() or not name.endswith(('.bam', '.cram', '.ubam', '.fastq', '.fq', '.fastq.gz', '.fq.gz')):
                continue
            row = identity(path)
            if row['bytes'] >= 1024**3:
                found[str(path)] = {**row, 'reason': 'completed_run_bulk_intermediate'}
    return list(found.values())


def preserve_results(root, release, libraries):
    results = root / 'results'
    if not results.is_dir():
        raise ValueError('Published result directory is missing')
    alignments = list(results.glob('*/alignments/*/*.bam')) + list(results.glob('*/alignments/*/*.cram'))
    if not alignments or any(p.is_symlink() for p in alignments):
        raise ValueError('Published final alignments must be independently retained regular files')
    if {row['sample_id'] for row in libraries} - {p.parent.name for p in alignments}:
        raise ValueError('A source library has no retained final alignment')
    release.mkdir(parents=True, exist_ok=True)
    shutil.copytree(results, release / 'results', dirs_exist_ok=True,
                    ignore=lambda directory, names: ['alignments'] if 'alignments' in names else [])
    return [identity(path) for path in alignments]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--input-plan', type=Path)
    parser.add_argument('--head-job')
    parser.add_argument('--release-dir', type=Path)
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--alignment-intermediates-only', action='store_true')
    parser.add_argument('--samtools-image', type=Path)
    parser.add_argument('--held', action='store_true', help='Explicitly held cases refuse intermediate cleanup')
    parser.add_argument('--controller-hook', help='Internal hook: must match SLURM_JOB_ID and the recorded case head')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    root = args.run_dir.resolve(strict=True)
    if args.alignment_intermediates_only:
        print(json.dumps(alignment_intermediates(root,args.apply,args.samtools_image,args.held,args.controller_hook),indent=2))
        return
    if not all((args.input_plan,args.head_job,args.release_dir,args.plan)):
        parser.error('Legacy cleanup requires --input-plan --head-job --release-dir --plan')
    completed(args.head_job)
    inputs = json.loads(args.input_plan.read_text())
    if Path(inputs['run_directory']).resolve() != root:
        raise ValueError('Input plan names another run')
    retained = preserve_results(root, args.release_dir, inputs['libraries'])
    if args.plan.exists():
        plan = json.loads(args.plan.read_text())
        if plan['run_directory'] != str(root) or str(plan['head_job']) != args.head_job:
            raise ValueError('Cleanup plan identifies another execution')
    else:
        plan = dict(version=VERSION, run_directory=str(root), head_job=args.head_job, created_at=datetime.now(timezone.utc).isoformat(),
                    input_plan=str(args.input_plan), retained_alignments=retained, files=candidates(root, inputs))
        args.plan.parent.mkdir(parents=True, exist_ok=True)
        args.plan.write_text(json.dumps(plan, indent=2) + '\n')
    print(json.dumps(dict(files=len(plan['files']), bytes=sum(r['bytes'] for r in plan['files']), apply=args.apply)), flush=True)
    if not args.apply:
        return
    journal = args.plan.with_suffix('.journal.jsonl')
    removed = []
    already_absent = []
    with journal.open('a') as handle:
        for row in plan['files']:
            path = Path(row['path'])
            if not path.is_relative_to(root / 'inputs') and not path.is_relative_to(root / 'work'):
                raise ValueError('Cleanup path outside the permitted run directories')
            if not path.exists():
                already_absent.append(str(path))
                continue
            observed = identity(path)
            if any(observed[k] != row[k] for k in ('bytes', 'device', 'inode', 'mtime_ns')):
                raise ValueError('Bulk file changed since planning: ' + str(path))
            path.unlink()
            removed.append(row)
            handle.write(json.dumps(dict(path=str(path), bytes=row['bytes'], removed_at=datetime.now(timezone.utc).isoformat())) + '\n')
            handle.flush()
    result = dict(completed_at=datetime.now(timezone.utc).isoformat(), plan=str(args.plan),
                  removed_files=len(removed), removed_logical_bytes=sum(r['bytes'] for r in removed),
                  already_absent=already_absent,
                  retained_alignments=retained, retained_results=str(args.release_dir / 'results'))
    args.plan.with_suffix('.complete.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
