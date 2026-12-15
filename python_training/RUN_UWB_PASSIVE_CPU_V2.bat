@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PYTHONUTF8=1"
set "UWB_PAUSE="
if "%~1"=="" set "UWB_PAUSE=1"
py -3.11 -c "import struct; assert struct.calcsize('P')==8" >nul 2>&1
if not errorlevel 1 goto py311
py -3.12 -c "import struct; assert struct.calcsize('P')==8" >nul 2>&1
if not errorlevel 1 goto py312
python -c "import sys,struct; assert sys.version_info[:2] in ((3,11),(3,12)) and struct.calcsize('P')==8" >nul 2>&1
if not errorlevel 1 goto pythonpath
echo ERROR: Install 64-bit Python 3.11 or 3.12 from https://www.python.org/downloads/windows/
echo Select Add Python to PATH during installation, then run this BAT again.
set "RC=1"
goto finish
:py311
set "PY=py -3.11"
goto launch
:py312
set "PY=py -3.12"
goto launch
:pythonpath
set "PY=python"
:launch
%PY% -c "import sys,pathlib; p=pathlib.Path(sys.argv[1]); s=p.read_text(encoding='utf-8'); exec(compile('\n'*(s.split('\n# UWB_EMBEDDED_PYTHON\n',1)[0].count('\n')+2)+s.split('\n# UWB_EMBEDDED_PYTHON\n',1)[1],str(p),'exec'))" "%~f0" %*
set "RC=%ERRORLEVEL%"
:finish
if defined UWB_PAUSE pause
exit /b %RC%
# UWB_EMBEDDED_PYTHON
import os, sys, json, hashlib, shutil, subprocess, re, argparse, traceback
from pathlib import Path
from datetime import datetime

BAT = Path(sys.argv[1]).resolve()
HERE = BAT.parent
BOOT = r"import sys,pathlib; p=pathlib.Path(sys.argv[1]); s=p.read_text(encoding='utf-8'); exec(compile('\n'*(s.split('\n# UWB_EMBEDDED_PYTHON\n',1)[0].count('\n')+2)+s.split('\n# UWB_EMBEDDED_PYTHON\n',1)[1],str(p),'exec'))"

def run(cmd, cwd=None, env=None, log=None):
    cmd = [str(x) for x in cmd]
    print('\n> ' + subprocess.list2cmdline(cmd), flush=True)
    if log is None:
        subprocess.run(cmd, cwd=cwd, env=env, check=True)
        return
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w', encoding='utf-8') as f, subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', bufsize=1) as p:
        try:
            for line in p.stdout:
                f.write(line); f.flush(); print(line, end='', flush=True)
            rc = p.wait()
        except BaseException:
            p.terminate(); p.wait(); raise
    if rc: raise subprocess.CalledProcessError(rc, cmd)

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def setup(root, env):
    venv=root/'.venv_cpu'; py=venv/'Scripts/python.exe'
    if not py.is_file(): run([sys.executable,'-m','venv',venv])
    # Preserve the existing working CPU torch installation.
    torch_check='import torch; assert torch.version.cuda is None and not torch.cuda.is_available(); print("CPU PyTorch:",torch.__version__)'
    torch_probe=subprocess.run([str(py),'-c',torch_check],env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
    if torch_probe.returncode:
        if 'application control policy' in (torch_probe.stdout+torch_probe.stderr).lower():
            print(torch_probe.stderr,flush=True)
            raise RuntimeError('Windows Application Control blocked PyTorch. Ask the policy administrator to review CodeIntegrity events.')
        run([py,'-m','pip','install','--index-url','https://download.pytorch.org/whl/cpu','torch>=2.1'],env=env)
    run([py,'-c',torch_check],env=env)
    # Fixed scientific stack for reproducibility; no unbounded newest-major upgrades.
    pins=['numpy==2.2.6','scipy==1.15.3','pandas==2.3.3','matplotlib==3.10.3','scikit-learn==1.6.1','python-dateutil==2.9.0.post0']
    run([py,'-m','pip','install','--only-binary=:all:',*pins,'-r',root/'reference/requirements.txt','-r',root/'requirements.txt','requests'],env=env)
    run([py,'-m','pip','check'],env=env)
    check='import numpy, scipy, pandas, matplotlib, sklearn, yaml, requests, pytest; print("Scientific stack ready; pandas:",pandas.__version__)'
    probe=subprocess.run([str(py),'-c',check],env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
    print(probe.stdout, end='',flush=True)
    if probe.returncode:
        print(probe.stderr,end='',flush=True)
        if 'application control policy' in (probe.stdout+probe.stderr).lower():
            print('\nWindows Application Control blocked a native library. No security settings have been changed.',flush=True)
            print('Review Event Viewer > Applications and Services Logs > Microsoft > Windows > CodeIntegrity > Operational (event 3077).',flush=True)
            print('Ask the policy administrator to approve the verified package if appropriate. Re-running pip cannot override this policy.',flush=True)
        raise RuntimeError('Dependency import verification failed. Training has not started.')
    return py


HELPER = 'class BristolTimestampParser:\n    """Normalize numeric milliseconds or HH:MM:SS[.fraction] to milliseconds.\n\n    Retain source order and clock rollover state across CSV chunks. Do not\n    reinterpret numeric milliseconds or synthesize a time axis.\n    """\n    DAY_MS = 86400000.0\n\n    def __init__(self):\n        self.mode = None\n        self.previous_clock = None\n        self.offset = 0.0\n\n    def parse(self, values):\n        text = values.astype(\'string\').str.strip()\n        if text.empty or text.isna().any():\n            raise ValueError(\'Empty or missing Bristol timestamps\')\n        numeric = pd.to_numeric(text, errors=\'coerce\')\n        if numeric.notna().all():\n            mode = \'numeric_ms\'\n            t = numeric.to_numpy(dtype=float)\n        elif text.str.fullmatch(r\'(?:[01]\\d|2[0-3]):[0-5]\\d:[0-5]\\d(?:\\.\\d{1,9})?\').all():\n            mode = \'clock_ms\'\n            raw = pd.to_timedelta(text).dt.total_seconds().to_numpy(dtype=float)*1000.0\n            # Choose the nearest day at each boundary, allowing modest packet\n            # interleaving around midnight without adding an extra day.\n            previous = raw[0] if self.previous_clock is None else self.previous_clock\n            jumps = np.diff(raw, prepend=previous)\n            days = np.cumsum((jumps < -self.DAY_MS/2).astype(int) -\n                             (jumps > self.DAY_MS/2).astype(int))\n            t = raw + self.offset + days*self.DAY_MS\n        else:\n            bad = text[~text.str.fullmatch(r\'(?:[01]\\d|2[0-3]):[0-5]\\d:[0-5]\\d(?:\\.\\d{1,9})?\')]\n            raise ValueError(f\'Invalid or mixed Bristol timestamps: {bad.head(3).tolist()}\')\n        if self.mode is not None and mode != self.mode:\n            raise ValueError(\'Bristol timestamp format changed between chunks\')\n        if not np.isfinite(t).all():\n            raise ValueError(\'Bad timestamps\')\n        if mode == \'clock_ms\':\n            self.previous_clock = raw[-1]\n            self.offset += days[-1]*self.DAY_MS\n        if self.mode is None:\n            print(f\'[BRISTOL TIME] {mode}; normalized to milliseconds\', flush=True)\n        self.mode = mode\n        return t\n\n'

def fix_bristol(pt):
    path=pt/'reference/scripts/prepare_bristol_measured.py'
    text=path.read_text(encoding='utf-8')
    marker='class BristolTimestampParser:'
    if marker in text and 't=timestamp_parser.parse(frame.timestamp)' in text:
        print('[PATCH] Bristol timestamp parser already updated.',flush=True)
        return
    changes=[('def accumulate(path,dynamic):', HELPER+'def accumulate(path,dynamic):'),
             ('groups={}; labels={}; origin=None; last=None; n=0','groups={}; labels={}; origin=None; last=None; n=0\n    timestamp_parser = BristolTimestampParser()'),
             ("t=pd.to_numeric(frame.timestamp,errors='raise').to_numpy(float)",'t=timestamp_parser.parse(frame.timestamp)'),
             ('# The published dataset specifies timestamps in milliseconds.','# Numeric timestamps are milliseconds; clock strings are normalized below.')]
    if any(text.count(a)!=1 for a,b in changes):
        raise RuntimeError('Unexpected Bristol source version; automatic patch not applied. Review the replacement script manually.')
    for a,b in changes: text=text.replace(a,b,1)
    compile(text,str(path),'exec')
    backup=path.with_suffix('.py.bak')
    if not backup.exists(): shutil.copy2(path,backup)
    temp=path.with_suffix('.py.tmp'); temp.write_text(text,encoding='utf-8'); temp.replace(path)
    print('[PATCH] Bristol clock timestamps fixed; backup:',backup,flush=True)

def locate():
    for p in (Path.cwd(), HERE, Path.cwd()/'python_training', HERE/'python_training'):
        if (p/'train_active_cnn.py').is_file() and (p/'reference/scripts/run_paper_passive.py').is_file():
            return p.resolve()
    raise RuntimeError('Put this BAT inside the existing python_training folder, or launch it from that folder.')

def plot_results(out):
    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    dest=out/'plots'; dest.mkdir(exist_ok=True)
    def save(fig, name):
        fig.tight_layout(); fig.savefig(dest/(name+'.png'),dpi=240,bbox_inches='tight'); fig.savefig(dest/(name+'.pdf'),bbox_inches='tight'); plt.close(fig)
    reports=[]
    for p in sorted((out/'active').glob('seed*/report.json')):
        r=json.loads(p.read_text()); reports.extend(dict(seed=r['seed'],method=m,**v) for m,v in r['test'].items())
    if reports:
        df=pd.DataFrame(reports); df.to_csv(out/'active_metrics.csv',index=False)
        labels=['raw','cir','variance','fusion']; metrics=['mae_m','rmse_m','p90_m']; x=np.arange(len(labels))
        fig,ax=plt.subplots(figsize=(8,4.5))
        for i,k in enumerate(metrics):
            v=df.groupby('method')[k].mean().reindex(labels)*100
            ax.bar(x+(i-1)*.24,v,.24,label=k[:-2].upper())
        ax.set_xticks(x, ['Raw range','CIR CNN','Variance CNN','Fusion']); ax.set_ylabel('Held-out distance error (cm)'); ax.legend(); ax.grid(axis='y',alpha=.2); save(fig,'active_distance_errors')
    for p in sorted((out/'logs').glob('active_train_seed*.log')):
        experts=[]; fusion=[]
        for line in p.read_text(encoding='utf-8',errors='replace').splitlines():
            m=re.search(r'experts (\d+)/\d+ validation best MAE \[([^]]+)\]',line)
            if m:
                try: experts.append([int(m[1]), *map(float,m[2].split(','))])
                except ValueError: pass
            m=re.search(r'fusion (\d+)/\d+ validation objective ([-+0-9.eE]+)',line)
            if m: fusion.append([int(m[1]),float(m[2])])
        if experts or fusion:
            fig,axes=plt.subplots(1,2,figsize=(10,4)); seed=p.stem.split('_')[-1]
            if experts:
                a=np.array(experts); axes[0].plot(a[:,0],100*a[:,1],label='CIR CNN'); axes[0].plot(a[:,0],100*a[:,2],label='Variance CNN'); axes[0].legend(); axes[0].set_ylabel('Best validation MAE (cm)')
                pd.DataFrame(experts,columns=['epoch','cir_best_mae_m','variance_best_mae_m']).to_csv(dest/f'{seed}_expert_history.csv',index=False)
            if fusion:
                a=np.array(fusion); axes[1].plot(a[:,0],a[:,1]); axes[1].set_ylabel('Validation objective')
                pd.DataFrame(fusion,columns=['epoch','validation_objective']).to_csv(dest/f'{seed}_fusion_history.csv',index=False)
            for ax in axes: ax.set_xlabel('Epoch'); ax.grid(alpha=.2)
            save(fig,'active_training_'+seed)
    # Keep native passive trajectory and CDF plots in their original directories.
    p=out/'passive/paper_results_raw.csv'
    if p.is_file():
        df=pd.read_csv(p); fig,ax=plt.subplots(figsize=(9,5))
        t=df.pivot_table(index='dataset',columns='method',values='tracking_rmse_cm',aggfunc='mean'); t.plot.bar(ax=ax,rot=0); ax.set_ylabel('Mean tracking RMSE (cm)'); ax.set_xlabel('Dataset'); ax.legend(fontsize=8); ax.grid(axis='y',alpha=.2); save(fig,'passive_benchmark_rmse')
    for group in ('ablation','sensitivity','training_sensitivity'):
        p=out/'passive'/f'paper_{group}_raw.csv'
        if not p.is_file(): continue
        df=pd.read_csv(p)
        if group=='training_sensitivity': df['variant']=df['parameter'].astype(str)+': '+df['value'].astype(str)
        t=df.pivot_table(index='variant',columns='dataset',values='tracking_rmse_cm',aggfunc='mean')
        if t.empty: continue
        fig,ax=plt.subplots(figsize=(max(8,len(t)*.65),5)); t.plot.bar(ax=ax,rot=35); ax.set_ylabel('Mean tracking RMSE (cm)'); ax.set_xlabel(''); ax.grid(axis='y',alpha=.2); save(fig,'passive_'+group)

def show_plots(out):
    # Interactive gallery, no web server or browser. One window rather than dozens.
    os.environ['MPLBACKEND']='TkAgg'
    import matplotlib
    matplotlib.use('TkAgg',force=True)
    import matplotlib.pyplot as plt
    import matplotlib.image as mpimg
    from matplotlib.widgets import Button
    files=sorted((out/'plots').glob('*.png'))+sorted((out/'passive').rglob('*.png'))
    if not files: print('No figures available.'); return
    fig,ax=plt.subplots(figsize=(11,7)); fig.subplots_adjust(bottom=.12,top=.91); ax.axis('off'); state=[0]
    def render():
        p=files[state[0]]; ax.clear(); ax.axis('off'); ax.imshow(mpimg.imread(p)); fig.suptitle(f'{state[0]+1}/{len(files)}  |  {p.relative_to(out)}',fontsize=11); fig.canvas.draw_idle()
    def move(n): state[0]=(state[0]+n)%len(files); render()
    prev=Button(fig.add_axes([.26,.025,.18,.06]),'Previous'); nxt=Button(fig.add_axes([.56,.025,.18,.06]),'Next'); prev.on_clicked(lambda e:move(-1)); nxt.on_clicked(lambda e:move(1)); fig.canvas.mpl_connect('key_press_event',lambda e:move(1) if e.key=='right' else move(-1) if e.key=='left' else None)
    render(); plt.show()

def main():
    p=argparse.ArgumentParser(description='UWB Python-only CPU training; no Node.js, website, or GPU.')
    p.add_argument('mode',nargs='?',choices=['passive','full'],default='passive')
    p.add_argument('--epochs',type=int); p.add_argument('--threads',type=int,default=max(1,min(8,(os.cpu_count() or 2)//2))); p.add_argument('--batch-size',type=int); p.add_argument('--no-show',action='store_true'); p.add_argument('--setup-only',action='store_true'); a=p.parse_args(sys.argv[2:])
    full=a.mode=='full'; epochs=a.epochs if a.epochs is not None else (50 if full else 10); batch=a.batch_size if a.batch_size is not None else (128 if full else 32)
    if epochs<1 or a.threads<1 or batch<2: p.error('epochs and threads must be positive; batch-size >=2')
    pt=locate(); ref=pt/'reference'; cache=pt/'CPU_DATA'; cache.mkdir(exist_ok=True)
    env=dict(os.environ,PYTHONUNBUFFERED='1',PYTHONUTF8='1',MPLBACKEND='Agg',CUDA_VISIBLE_DEVICES='-1'); env.pop('ALLOW_SYNTHETIC',None)
    for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'): env[name]=str(a.threads)
    print(f'Python training: {pt}\nMode: {a.mode} | CPU threads: {a.threads} | epochs: {epochs} | batch: {batch}',flush=True)
    py=setup(pt,env)
    fix_bristol(pt)
    if a.setup_only:
        print('CPU dependency setup complete. No training started.',flush=True); return 0
    out=pt/'CPU_RESULTS'/datetime.now().strftime('%Y%m%d_%H%M%S_%f'); out.mkdir(parents=True); logs=out/'logs'; publish=out/'weights_patch'; status={'mode':a.mode,'device':'cpu','threads':a.threads,'epochs':epochs,'batch_size':batch,'stages':{}}
    cases=['1','2','3'] if full else ['1']; seeds=['11','22','33'] if full else ['11']; status.update(passive_cases=cases,seeds=seeds)
    def save(): (out/'status.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
    def cmd(name,*args,cwd=pt): run([py,'-u',*args],cwd=cwd,env=env,log=logs/(name+'.log'))
    def stage(name,task):
        status['stages'][name]='running'; save(); print('\nSTART '+name,flush=True)
        try: task(); status['stages'][name]='complete'; print('END '+name,flush=True)
        except Exception as e: status['stages'][name]='failed: '+str(e); traceback.print_exc()
        finally: save()
    def copy_weights(src,dst):
        manifest=json.loads((src/'manifest.json').read_text()); assert sha(src/'model.json')==manifest['sha256']; assert manifest['provenance'].startswith('measured')
        dst.mkdir(parents=True,exist_ok=True)
        for f in ('model.json','manifest.json'): shutil.copy2(src/f,dst/f)
    def passive():
        dest=out/'passive'; options=['--extended']+(['--training-sweep'] if full else [])
        cmd('passive',ref/'scripts/run_paper_passive.py','--cache',cache/'passive','--output',dest,'--epochs',str(epochs),'--batch-size',str(batch),'--cases',*cases,'--seeds',*seeds,*options,cwd=ref)
        for dataset in ('eth','bristol'):
            weights=dest/dataset/'exported_weights'; ckpt=dest/dataset/'checkpoints/case1_seed11'
            cmd('passive_export_'+dataset,pt/'export_js.py',ckpt,'--provenance','measured','--indexing','corrected','--output',weights)
            if dataset=='eth': copy_weights(weights,publish/'web/weights/js')
    try:
        stage('passive',passive)
    finally:
        if (out/'passive/paper_results_raw.csv').is_file() or list((out/'passive').rglob('*.png')):
            stage('plots',lambda: cmd('plot_export','-c',BOOT,BAT,'--plot-worker',out))
        else:
            status['stages']['plots']='skipped: no training results'; save()
        status['complete']=all(v=='complete' for v in status['stages'].values()); save()
        if list(publish.rglob('model.json')): print('Weights ZIP:',shutil.make_archive(str(out)+'_WEIGHTS_PATCH','zip',publish),flush=True)
        print('Results ZIP:',shutil.make_archive(str(out)+'_RESULTS','zip',out),flush=True)
        print('Results folder:',out,flush=True); print(json.dumps(status,indent=2),flush=True)
    if not a.no_show and status['stages'].get('plots')=='complete':
        try: run([py,'-c',BOOT,BAT,'--show-worker',out],env=env)
        except Exception as e: print('Plot window unavailable:',e,'Open the saved PNG/PDF files in',out/'plots',flush=True)
    return 0 if status['complete'] else 1

try:
    if len(sys.argv)>2 and sys.argv[2]=='--plot-worker': plot_results(Path(sys.argv[3])); sys.exit(0)
    if len(sys.argv)>2 and sys.argv[2]=='--show-worker': show_plots(Path(sys.argv[3])); sys.exit(0)
    sys.exit(main())
except KeyboardInterrupt:
    print('\nStopped by user. Existing files and cache preserved.'); sys.exit(130)
except Exception as e:
    traceback.print_exc(); sys.exit(1)
