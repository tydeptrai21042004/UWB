# Run this entire file as one Google Colab cell, after applying the patch to GitHub.
import os, sys, shutil, subprocess, time, zipfile
from pathlib import Path
from google.colab import files
from IPython.display import display, FileLink

GITHUB = 'https://github.com/tydeptrai21042004/UWB.git'
TRAIN_ACTIVE = True
TRAIN_PASSIVE = True
ACTIVE_SOURCE = 'public'  # 'public' (automatic Zenodo) or 'local' (your own labelled JSONL)
ACTIVE_DATA = '/content/active_measurements.jsonl'
ACTIVE_DATA_URL = ''  # optional HTTPS link to your own JSONL when ACTIVE_SOURCE='local'
ACTIVE_MAX_WINDOWS_PER_ANCHOR_SPLIT = 3000
ACTIVE_CACHE = Path('/content/UWB_ACTIVE_DATA')
ACTIVE_SEED = 11
ACTIVE_BATCH_SIZE = 128
EPOCHS = 50
ACTIVE_AUGMENT = .25  # training only; validation and test unchanged
ACTIVE_FINE_TUNE_DATA = ''  # optional independently labelled local JSONL
PASSIVE_FINE_TUNE_RECORDING = ''  # optional passive_local_recording.json exported by UI
PASSIVE_FINE_TUNE_MAT = ''  # optional local labelled MAT on the same delay grid
PASSIVE_FINE_TUNE_SPLITS = ''  # JSON train/val/test indices + per-frame session IDs
FINE_TUNE_EPOCHS = 10
CASES = [1, 2, 3]
SEEDS = [11, 22, 33]
REPO = Path('/content/UWB')
OUT = Path('/content/UWB_DUAL_RESULTS') / time.strftime('%Y%m%d_%H%M%S')
CACHE = Path('/content/UWB_ETH_REAL_DATA')

def run(*args):
    subprocess.run([str(a) for a in args], check=True)

shutil.rmtree(REPO, ignore_errors=True)
run('git', 'clone', '--depth', '1', GITHUB, REPO)
run('git', '-C', REPO, 'rev-parse', 'HEAD')
REF = REPO/'python_training/reference'
run(sys.executable, '-m', 'pip', 'install', '-q', '-r', REF/'requirements.txt', 'requests')
OUT.mkdir(parents=True, exist_ok=True)
os.environ['MPLBACKEND'] = 'Agg'
if TRAIN_ACTIVE:
    if ACTIVE_SOURCE == 'public':
        data = ACTIVE_CACHE/'active_public.jsonl'
        run(sys.executable, '-u', REPO/'python_training/prepare_active_public.py', '--cache', ACTIVE_CACHE, '--output', data, '--max-windows', ACTIVE_MAX_WINDOWS_PER_ANCHOR_SPLIT)
        shutil.copy2(data.with_suffix('.audit.json'), OUT/'active_dataset_audit.json')
        source = 'bregar'
    elif ACTIVE_SOURCE == 'local':
        data = Path(ACTIVE_DATA)
        if not data.is_file() and ACTIVE_DATA_URL:
            import requests
            if not ACTIVE_DATA_URL.startswith('https://'): raise ValueError('HTTPS data URL required')
            data.parent.mkdir(parents=True, exist_ok=True)
            with requests.get(ACTIVE_DATA_URL, stream=True, timeout=(30,120)) as r:
                r.raise_for_status()
                with data.with_suffix('.part').open('wb') as f:
                    for b in r.iter_content(1024*1024): f.write(b)
            data.with_suffix('.part').replace(data)
        if not data.is_file(): raise FileNotFoundError('Set ACTIVE_DATA or ACTIVE_DATA_URL for local labelled sessions')
        source = 'user'
    else: raise ValueError('ACTIVE_SOURCE must be public or local')
    active = OUT/'active_results'
    run(sys.executable, '-u', REPO/'python_training/train_active_cnn.py', '--data', data, '--output', active, '--epochs', EPOCHS, '--seed', ACTIVE_SEED, '--batch-size', ACTIVE_BATCH_SIZE, '--source', source, '--augment', ACTIVE_AUGMENT)
    if ACTIVE_FINE_TUNE_DATA:
        tuned=OUT/'active_finetuned'
        run(sys.executable,'-u',REPO/'python_training/train_active_cnn.py','--data',ACTIVE_FINE_TUNE_DATA,'--output',tuned,'--epochs',FINE_TUNE_EPOCHS,'--seed',ACTIVE_SEED,'--batch-size',ACTIVE_BATCH_SIZE,'--source','user','--init',active/'checkpoint.pt','--augment',ACTIVE_AUGMENT,'--lr',.0001)
        active=tuned
    target = OUT/'publish/web/weights/active_cnn'; target.mkdir(parents=True, exist_ok=True)
    for name in ['model.json','manifest.json']:
        shutil.copy2(active/name, target/name)
if TRAIN_PASSIVE:
    passive = OUT/'passive_results'
    run(sys.executable, '-u', REF/'scripts/run_eth_measured.py', '--cache', CACHE, '--output', passive, '--epochs', EPOCHS, '--batch-size', 128, '--window', .1, '--min-packets', 5, '--cases', *CASES, '--seeds', *SEEDS, '--export-js', '--export-replay')
    if PASSIVE_FINE_TUNE_RECORDING:
        PASSIVE_FINE_TUNE_MAT=OUT/'passive_local.mat'; PASSIVE_FINE_TUNE_SPLITS=OUT/'passive_local_splits.json'
        run(sys.executable,REF/'scripts/prepare_local_passive.py','--recording',PASSIVE_FINE_TUNE_RECORDING,'--reference',CACHE/'eth_measured.mat','--output',PASSIVE_FINE_TUNE_MAT,'--splits',PASSIVE_FINE_TUNE_SPLITS)
    if PASSIVE_FINE_TUNE_MAT:
        if not PASSIVE_FINE_TUNE_SPLITS: raise ValueError('Provide independent local session splits')
        tuned=OUT/'passive_finetuned'
        run(sys.executable,'-u',REF/'scripts/finetune_local_passive.py','--data',PASSIVE_FINE_TUNE_MAT,'--splits',PASSIVE_FINE_TUNE_SPLITS,'--init',passive/'checkpoints'/f'case{CASES[0]}_seed{SEEDS[0]}','--output',tuned,'--epochs',FINE_TUNE_EPOCHS)
        passive=tuned
    target = OUT/'publish/web/weights/js'; target.mkdir(parents=True, exist_ok=True)
    for name in ['model.json','manifest.json']:
        shutil.copy2(passive/'web_weights'/name, target/name)
if not (TRAIN_ACTIVE or TRAIN_PASSIVE):
    raise ValueError('Enable at least one training mode')
archive = shutil.make_archive(str(OUT), 'zip', OUT)
weights_archive = shutil.make_archive(str(OUT)+'_weights_patch','zip',OUT/'publish')
print('Passive research weights require live preprocessing/domain verification before use.')
display(FileLink(archive)); display(FileLink(weights_archive))
files.download(weights_archive)
