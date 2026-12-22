#!/usr/bin/env python3
"""Bounded, read-only Slurm failure classification for the Fir recovery overlay."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess

VERSION = '1.0.0'
RETRY_STATES = {'TIMEOUT', 'NODE_FAIL', 'BOOT_FAIL', 'PREEMPTED'}
NATIVE_RETRY_EXITS = {*range(130, 146), 104, *range(175, 178)}


def policy(star_min_hours=12, exclude_nodes='fc30622,fc30628'):
    if not 1 <= star_min_hours <= 112:
        raise ValueError('STAR minimum must be 1..112 hours (retry must fit Fir 168h ceiling)')
    nodes = list(dict.fromkeys(exclude_nodes.split(',')))
    if not nodes or any(not re.fullmatch(r'fc[0-9]+', n) for n in nodes):
        raise ValueError('Fir recovery exclusions must be comma-separated literal fc node names')
    return dict(version=VERSION, site='fir', star_min_hours=star_min_hours,
                retry_multiplier=1.5, max_retries=1, max_hours=168,
                exclude_nodes=','.join(nodes))


def classify(exit_status, work_dir, runner=subprocess.run):
    """Unknown exits retry only on one exact job's scheduler allocation record."""
    work_dir = Path(work_dir)
    result = dict(observed_at=datetime.now(timezone.utc).isoformat(),
                  exit_status=exit_status, strategy='finish', reason='non-retryable exit')
    if exit_status in NATIVE_RETRY_EXITS:
        result.update(strategy='retry', reason='unchanged native retryable exit')
    elif exit_status is None or exit_status < 0 or exit_status == 2147483647:
        result['reason'] = 'unknown exit; scheduler confirmation unavailable'
        try:
            job = (work_dir/'.wigits-slurm-job-id').read_text().strip()
            if not re.fullmatch(r'[1-9][0-9]*', job):
                raise ValueError('Missing literal Slurm job ID')
            reply = runner(['sacct', '-n', '-P', '-X', '-j', job,
                            '--format=JobIDRaw,State,ExitCode'],
                           capture_output=True, text=True, timeout=20, check=True)
            records = [line.strip().split('|') for line in reply.stdout.splitlines() if line.strip()]
            records = [r for r in records if len(r) >= 3 and r[0] == job]
            if len(records) != 1:
                raise ValueError('No unique exact Slurm allocation record')
            state = records[0][1].split()[0].rstrip('+')
            result.update(job_id=job, scheduler_state=state,
                          scheduler_exit=records[0][2],
                          reason='scheduler-confirmed '+state,
                          strategy='retry' if state in RETRY_STATES else 'finish')
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            result['confirmation_error'] = str(error)
    # Diagnostics never delete files, alter exit codes or invoke scheduler mutations.
    try:
        target = work_dir/'.wigits-recovery-decision.json'
        temporary = target.with_suffix('.tmp')
        temporary.write_text(json.dumps(result, indent=2)+'\n')
        temporary.replace(target)
    except OSError:
        pass  # A diagnostic write refusal cannot turn an unconfirmed failure into retry.
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    validate = sub.add_parser('policy')
    validate.add_argument('--star-min-hours', type=int, default=12)
    validate.add_argument('--exclude-nodes', default='fc30622,fc30628')
    check = sub.add_parser('classify')
    check.add_argument('--exit-status', type=int)
    check.add_argument('--work-dir', type=Path, required=True)
    args = parser.parse_args()
    if args.mode == 'policy':
        print(json.dumps(policy(args.star_min_hours, args.exclude_nodes), indent=2))
    else:
        print(classify(args.exit_status, args.work_dir)['strategy'])


if __name__ == '__main__':
    main()
