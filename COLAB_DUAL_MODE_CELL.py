# Run this entire file as one Google Colab cell, after applying the patch to GitHub.
import os, sys, shutil, subprocess, time, zipfile
from pathlib import Path
from google.colab import files
from IPython.display import display, FileLink

GITHUB = 'https://github.com/tydeptrai21042004/UWB.git'
TRAIN_ACTIVE = True
TRAIN_PASSIVE = True
ACTIVE_DATA = '/content/active_measurements.jsonl'  # export from updated active.html
ACTIVE_SEED = 11
ACTIVE_BATCH_SIZE = 128
EPOCHS = 50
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
    data = Path(ACTIVE_DATA)
    if not data.is_file():
        print('Upload the real labeled active_measurements.jsonl exported by the active dashboard.')
        uploaded = files.upload()
        if not uploaded:
            raise ValueError('Upload labelled JSONL files from the updated active dashboard')
        data = OUT/'active_measurements.jsonl'
        data.write_bytes(b'\n'.join(v.rstrip(b'\n') for v in uploaded.values())+b'\n')
    active = OUT/'active_results'
    run(sys.executable, '-u', REPO/'python_training/train_active_cnn.py', '--data', data, '--output', active, '--epochs', EPOCHS, '--seed', ACTIVE_SEED, '--batch-size', ACTIVE_BATCH_SIZE)
    target = OUT/'publish/web/weights/active_cnn'; target.mkdir(parents=True, exist_ok=True)
    for name in ['model.json','manifest.json']:
        shutil.copy2(active/name, target/name)
if TRAIN_PASSIVE:
    passive = OUT/'passive_results'
    run(sys.executable, '-u', REF/'scripts/run_eth_measured.py', '--cache', CACHE, '--output', passive, '--epochs', EPOCHS, '--batch-size', 128, '--window', .1, '--min-packets', 5, '--cases', *CASES, '--seeds', *SEEDS, '--export-js')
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
