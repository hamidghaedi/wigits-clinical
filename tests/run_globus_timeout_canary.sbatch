#!/usr/bin/env bash
#SBATCH --job-name=globus-timeout-canary
#SBATCH --cpus-per-task=1
#SBATCH --mem=1G
#SBATCH --time=00:05:00
set -euo pipefail
repo="${1:?published repository}"
out="${2:?new synthetic output directory}"
mkdir -p "$out"
export PYTHONDONTWRITEBYTECODE=1
python3 - "$repo" "$out" <<'PY'
import importlib.util,json,pathlib,sys
repo,out=map(pathlib.Path,sys.argv[1:]);spec=importlib.util.spec_from_file_location('dm',repo/'workflow/fir_data_management.py');dm=importlib.util.module_from_spec(spec);spec.loader.exec_module(dm)
cli=out/'fake-globus'
cli.write_text('#!/usr/bin/env python3\nimport json,time\ntime.sleep(1.2)\nprint(json.dumps(dict(type="dir")))\n');cli.chmod(0o700)
cfg=dict(globus=str(cli),fir_collection='TEST',nearline_root='/synthetic/nearline',rc2_collection='TEST',rc2_alignment_root='/synthetic/alignments',globus_timeout_seconds=1)
try:dm.preflight(cfg)
except ValueError as error:assert 'did not answer within 1 seconds' in str(error)
else:raise AssertionError('Short deadline did not reject slow test process')
cfg['globus_timeout_seconds']=300
result=dm.preflight(cfg);assert result['status']=='READY' and result['globus_timeout_seconds']==300
(out/'completion.json').write_text(json.dumps(dict(status='PASS',scope='real subprocess deadlines with a synthetic slow CLI; no credentials or network used',preflight=result),indent=2)+'\n');print(json.dumps(result))
PY
