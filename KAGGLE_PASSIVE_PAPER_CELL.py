# Run as ONE Kaggle Python cell. Enable Internet and GPU.
import os, sys, subprocess, shutil
from pathlib import Path
WORK=Path('/kaggle/working'); REPO=WORK/'UWB_paper_runner'; OUT=WORK/'UWB_PASSIVE_PAPER_RESULTS'; CACHE=WORK/'UWB_PAPER_DATA'
EPOCHS=50; BATCH_SIZE=128; CASES=[1,2,3]; SEEDS=[11,22,33]
RUN_TRAINING_SWEEP=True # False: main benchmark + inference-only ablation/sensitivity
if not REPO.exists():
    subprocess.run(['git','clone','--depth','1','https://github.com/tydeptrai21042004/UWB.git',str(REPO)],check=True)
else:
    subprocess.run(['git','-C',str(REPO),'pull','--ff-only'],check=True)
REF=REPO/'python_training/reference'
subprocess.run([sys.executable,'-m','pip','install','-q','-r',str(REF/'requirements.txt')],check=True)
OUT.mkdir(parents=True,exist_ok=True)
try:
    subprocess.run([sys.executable,'-u',str(REF/'scripts/run_paper_passive.py'),'--cache',str(CACHE),'--output',str(OUT),'--extended',*(['--training-sweep'] if RUN_TRAINING_SWEEP else []),'--epochs',str(EPOCHS),'--batch-size',str(BATCH_SIZE),'--cases',*map(str,CASES),'--seeds',*map(str,SEEDS)],check=True)
finally:
    # Preserve completed experiment results and audit even on a failed run.
    print('Results archive:',shutil.make_archive(str(WORK/'UWB_PASSIVE_PAPER_RESULTS'),'zip',OUT),flush=True)
