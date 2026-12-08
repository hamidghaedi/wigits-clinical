#!/usr/bin/env python3
"""Read-only, exact-allocation OOM confirmation for bounded Fir coverage QC retry."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

VERSION = '1.0.0'


def classify(work_dir, attempt, memory_gib, exit_status=None, runner=subprocess.run):
    root=Path(work_dir)
    result=dict(policy='fir-bammetrics-v2', observed_at=datetime.now(timezone.utc).isoformat(),
                attempt=attempt, memory_gib=memory_gib, exit_status=exit_status,
                strategy='finish', reason='unconfirmed failure')
    if attempt >= 2 or memory_gib >= 512:
        result['reason']='bounded retry or memory ceiling exhausted'
    elif exit_status == 0:
        result['reason']='successful exit is not a retry candidate'
    else:
        try:
            job=(root/'.wigits-qc-slurm-job-id').read_text().strip()
            if not re.fullmatch(r'[1-9][0-9]*',job):raise ValueError('Missing literal captured Slurm job ID')
            reply=runner(['sacct','-n','-P','-j',job,'--format=JobIDRaw,State,ExitCode,MaxRSS,ReqMem'],
                         capture_output=True,text=True,timeout=20,check=True)
            records=[line.strip().split('|') for line in reply.stdout.splitlines() if line.strip()]
            exact=[r for r in records if len(r)>=5 and r[0]==job]
            if len(exact)!=1:raise ValueError('No unique exact allocation record')
            state=exact[0][1].split()[0].rstrip('+')
            result.update(job_id=job,scheduler_state=state,scheduler_exit=exact[0][2],
                          accounting=[r for r in records if r[0] in (job,job+'.batch')],
                          reason='scheduler-confirmed '+state,
                          strategy='retry' if state=='OUT_OF_MEMORY' else 'finish')
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            result['confirmation_error']=str(error)
    try:
        target=root/'.wigits-qc-failure.json';tmp=target.with_suffix('.tmp')
        tmp.write_text(json.dumps(result,indent=2)+'\n');tmp.replace(target)
    except OSError:pass
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work-dir',type=Path,required=True)
    p.add_argument('--attempt',type=int,required=True)
    p.add_argument('--memory-gib',type=int,required=True)
    p.add_argument('--exit-status',type=int)
    a=p.parse_args()
    if a.attempt<1 or a.memory_gib<1:p.error('Positive attempt and memory required')
    print(classify(a.work_dir,a.attempt,a.memory_gib,a.exit_status)['strategy'])


if __name__=='__main__':main()
