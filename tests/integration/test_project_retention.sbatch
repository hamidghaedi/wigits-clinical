#!/usr/bin/env bash
#SBATCH --cpus-per-task=1
#SBATCH --mem=1G
#SBATCH --time=00:10:00
set -euo pipefail
repo="${1:?published source checkout}"
project="${2:?new synthetic project test directory}"
python3 - "$repo" "$project" <<'PY'
import json,os,stat,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1])/'workflow'))
import fir_data_management as dm
root=Path(sys.argv[2]);root.mkdir(parents=True,exist_ok=False)
gid=root.stat().st_gid
assert gid!=os.getgid(),'Use a shared project path with a different project group'
with tempfile.TemporaryDirectory() as tmp:
    source=Path(tmp)/'source';(source/'nested').mkdir(parents=True)
    source.chmod(0o750);(source/'nested').chmod(0o750)
    (source/'nested/log.txt').write_text('synthetic retained log\n')
    dest=root/'deliverables/case/logs'
    dm.copy_project_tree(source,dest,root)
    before=(dest/'nested/log.txt').stat()
    dm.copy_project_tree(source,dest,root)
    assert (dest/'nested/log.txt').stat().st_ino==before.st_ino
    (source/'nested/log.txt').write_text('updated synthetic retained log\n')
    dm.copy_project_tree(source,dest,root)
    assert (dest/'nested/log.txt').stat().st_ino!=before.st_ino
    # Reproduce legacy copytree: mode 0750 loses inherited setgid.
    dest.chmod(0o750)
    failed=dest/'nested/log.txt';os.chown(failed,-1,os.getgid())
    temporary=dest/'delivery.json.writing';temporary.touch();os.chown(temporary,-1,os.getgid())
    dm.copy_project_tree(source,dest,root)
    dm.project_save(dest/'delivery.json',dict(status='COMPLETE'),root)
    for path in root.rglob('*'):
        assert path.stat().st_gid==gid,(path,path.stat().st_gid,gid)
        if path.is_dir():assert path.stat().st_mode & stat.S_ISGID,path
    assert failed.read_text()=='updated synthetic retained log\n'
    assert not source.stat().st_mode & stat.S_ISGID
dm.project_save(root/'result.json',dict(status='PASS',project_gid=gid,primary_gid=os.getgid(),patient_files_read=0),root)
print((root/'result.json').read_text())
PY
