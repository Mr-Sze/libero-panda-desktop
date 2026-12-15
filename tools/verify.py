"""Verify the frozen Windows distribution and write relocatable LIBERO settings."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
mode = sys.argv[1].lower() if len(sys.argv) > 1 else 'full'
groups = {'core', mode} if mode != 'full' else {'core', 'qwen', 'smol'}
lock = json.loads((ROOT / 'release-lock.json').read_text(encoding='utf-8'))
prefixes = []
def verify(name, sha):
    path = ROOT / name
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != sha:
            raise RuntimeError(f'File checksum mismatch: {name}')

for entry in lock['artifacts']:
    if entry['group'] not in groups:
        continue
    if 'archive' in entry:
        prefixes.extend(p+'/' for p in entry['roots'])
    else:
        print('Checking', entry['path'], flush=True)
        verify(entry['path'], entry['sha256'])
count = 0
for line in (ROOT / 'runtime.sha256').read_text(encoding='utf8').splitlines():
    sha, name = line.split('  ', 1)
    if name.startswith(tuple(prefixes)):
        verify(name, sha)
        count += 1
        if count % 3000 == 0:
            print('Verified',count,'runtime files...',flush=True)
for line in (ROOT / 'application.sha256').read_text(encoding='utf8').splitlines():
    sha, name = line.split('  ', 1)
    verify(name, sha)
print('SHA-256 verified for the application, selected models and', count, 'runtime files.', flush=True)

# JSON is a YAML subset. ASCII escapes also work with legacy Windows locales.
libero = WORK / 'env/Lib/site-packages/libero/libero'
paths = dict(benchmark_root=libero, assets=libero/'assets', bddl_files=libero/'bddl_files',
             init_states=libero/'init_files', datasets=libero.parent/'datasets')
for name in ('config','mpl','interface_cache'):
    (WORK/name).mkdir(exist_ok=True)
config = WORK/'config/config.yaml'
config.write_text(json.dumps({k:str(v) for k,v in paths.items()}, indent=2),encoding='ascii')
os.chdir(ROOT/'outputs')
sys.path.insert(0, str(ROOT/'outputs'))
from panda import TASKS, get_libero_path
import semantic_plan, panda_ops, panda_joints, tkinter
for key in ('assets','bddl_files','init_states'):
    path = Path(get_libero_path(key))
    if path != paths[key] or not path.is_dir():
        raise RuntimeError('Invalid LIBERO location: '+str(path))
for task, _ in TASKS:
    if not (paths['init_states']/'libero_goal'/(task+'.pruned_init')).is_file():
        raise RuntimeError('Missing scene: '+task)
if len(panda_ops.NAMES)!=38 or len(TASKS)!=10:
    raise RuntimeError('Unexpected operation catalog or task count')
case = WORK / 'semantic/ops-v7/test.py'
run = subprocess.run([sys.executable,'-B','-s','-X','utf8','-'],input=case.read_bytes().decode('utf-8-sig').encode('utf-8'),
                     stdout=subprocess.PIPE,check=True)
passed = sum(line.startswith(b'PASS') for line in run.stdout.splitlines())
if passed != 72:
    raise RuntimeError(f'Only {passed} planning cases passed')
print(f'OK: {len(TASKS)} scenes, {len(panda_ops.NAMES)} primitives, {passed} planner tests.')
if 'qwen' in groups:
    subprocess.run([str(WORK/'semantic/q9/llama/llama-server.exe'),'--version'],check=True)
if 'smol' in groups:
    import vla_prompt
    subprocess.run([str(WORK/'vla/runtime/python.exe'),'-I','-B','-c',
                    'import sys; sys.path.insert(0,"modules"); import torch, transformers; print("torch",torch.__version__,"CUDA available:",torch.cuda.is_available())'],
                   cwd=WORK/'vla',check=True)
print('LIBERO root:',libero)
