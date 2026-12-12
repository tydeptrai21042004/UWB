# Single Google Colab cell. Apply patch and push to GitHub before running.
import os, sys, shutil, subprocess, time
from pathlib import Path
from IPython.display import display, FileLink
GITHUB = 'https://github.com/tydeptrai21042004/UWB.git'
EPOCHS = 50
CASES = [1, 2, 3]
SEEDS = [11, 22, 33]
BATCH_SIZE = 128
WINDOW_SECONDS = .1
MIN_PACKETS = 5
PREPARE_ONLY = False
EXPORT_JS = False  # Research weights only; validate live preprocessing first.
REPO = Path('/content/UWB')
CACHE = Path('/content/UWB_ETH_REAL_DATA')
OUT = Path('/content/UWB_ETH_RESULTS') / time.strftime('%Y%m%d_%H%M%S')
shutil.rmtree(REPO, ignore_errors=True)
subprocess.run(['git','clone','--depth','1',GITHUB,str(REPO)],check=True)
subprocess.run(['git','-C',str(REPO),'rev-parse','HEAD'],check=True)
REF=REPO/'python_training/reference'
subprocess.run([sys.executable,'-m','pip','install','-q','-r',str(REF/'requirements.txt'),'requests'],check=True)
args=[sys.executable,'-u',str(REF/'scripts/run_eth_measured.py'),'--cache',str(CACHE),'--output',str(OUT),'--epochs',str(EPOCHS),'--batch-size',str(BATCH_SIZE),'--window',str(WINDOW_SECONDS),'--min-packets',str(MIN_PACKETS),'--cases',*map(str,CASES),'--seeds',*map(str,SEEDS)]
if PREPARE_ONLY: args.append('--prepare-only')
if EXPORT_JS and not PREPARE_ONLY: args.append('--export-js')
os.environ['MPLBACKEND']='Agg'
subprocess.run(args,check=True)
if not PREPARE_ONLY:
    archive=shutil.make_archive(str(OUT),'zip',OUT)
    display(FileLink(archive))
