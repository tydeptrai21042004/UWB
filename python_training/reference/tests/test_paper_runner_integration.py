"""Orchestration checks: generated fixture metadata, never measured results."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
import pandas as pd
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import run_paper_passive as runner

def setup(monkeypatch,tmp_path,fail_second=False,bad_rows=False,prepare_only=False):
    cache=tmp_path/'cache';out=tmp_path/'out';events=[]
    args=['run','--cache',str(cache),'--output',str(out),'--epochs','1','--cases','1','--seeds','11']
    if prepare_only:args.append('--prepare-only')
    monkeypatch.setattr(sys,'argv',args)
    def prepare(cmd,check):
        file=Path(cmd[cmd.index('--output')+1]);name=file.parent.name;events.append('prepare:'+name)
        if name=='bristol' and fail_second:raise RuntimeError('fixture acquisition failure')
        file.parent.mkdir(parents=True,exist_ok=True);file.touch();file.with_suffix('.json').write_text(json.dumps({'fixture':True}))
    monkeypatch.setattr(runner.subprocess,'run',prepare)
    monkeypatch.setattr(runner,'load_uwb_mat',lambda p:SimpleNamespace(description='ETH Zurich measured fixture' if p.parent.name=='eth' else 'Bristol measured fixture',num_time=100,num_links=6 if p.parent.name=='eth' else 21))
    def benchmark(cfg):
        events.append('train:'+Path(cfg.output_dir).name)
        methods=runner.MAIN[:-1] if bad_rows else runner.MAIN
        return pd.DataFrame([dict(method=m,case=1,seed=11,source_doi=runner.REGISTRY.get(m,{}).get('doi',''),tracking_rmse_cm=1.,tracking_mae_cm=1.,tracking_median_cm=1.,tracking_p90_cm=1.,total_ms_per_update=1.) for m in methods]),None
    monkeypatch.setattr(runner,'run_benchmark',benchmark)
    return out,events

def test_both_datasets_before_any_training(monkeypatch,tmp_path):
    out,events=setup(monkeypatch,tmp_path);runner.main()
    assert events==['prepare:eth','prepare:bristol','train:eth','train:bristol']
    rows=pd.read_csv(out/'paper_results_raw.csv');assert len(rows)==8;assert set(rows.dataset)=={'eth','bristol'}
    assert (out/'paper_summary.tex').exists() and (out/'references.bib').exists()

def test_failed_second_dataset_blocks_gpu_training(monkeypatch,tmp_path):
    out,events=setup(monkeypatch,tmp_path,fail_second=True)
    with pytest.raises(RuntimeError,match='acquisition failure'):runner.main()
    assert events==['prepare:eth','prepare:bristol'];assert not (out/'paper_results_raw.csv').exists()

def test_incomplete_result_rows_fail(monkeypatch,tmp_path):
    out,events=setup(monkeypatch,tmp_path,bad_rows=True)
    with pytest.raises(RuntimeError,match='completeness'):runner.main()
    assert not (out/'paper_summary.tex').exists()

def test_prepare_only_never_trains(monkeypatch,tmp_path):
    out,events=setup(monkeypatch,tmp_path,prepare_only=True);runner.main()
    assert events==['prepare:eth','prepare:bristol'];assert (out/'dataset_budget.json').exists()

def test_extended_results_are_separate_and_complete(monkeypatch,tmp_path):
    out,events=setup(monkeypatch,tmp_path)
    monkeypatch.setattr(sys,'argv',sys.argv+['--extended'])
    old=runner.run_benchmark
    def benchmark(cfg):
        from uwb_tracking.paper_sensitivity import ABLATIONS,sensitivity_plan
        assert cfg.paper_extensions
        folder=Path(cfg.output_dir)/'figures';folder.mkdir(parents=True)
        rows=[('ablation',v) for v in ABLATIONS]+[('sensitivity',f'{f}:{v}') for f,v,_,_ in sensitivity_plan(cfg.particle_filter)]
        pd.DataFrame([dict(group=g,variant=v,case=1,seed=11,tracking_rmse_cm=1.,tracking_mae_cm=1.,tracking_p90_cm=1.,tof_mae_ns=1.,pf_ms_per_update=1.) for g,v in rows]).to_csv(folder/'paper_extensions_case1_seed11.csv',index=False)
        return old(cfg)
    monkeypatch.setattr(runner,'run_benchmark',benchmark);runner.main()
    assert len(pd.read_csv(out/'paper_results_raw.csv'))==8
    assert len(pd.read_csv(out/'paper_ablation_raw.csv'))==16
    assert len(pd.read_csv(out/'paper_sensitivity_raw.csv'))==24

def test_training_sweep_keeps_reference_and_separate_outputs(monkeypatch,tmp_path):
    out,events=setup(monkeypatch,tmp_path)
    monkeypatch.setattr(sys,'argv',sys.argv+['--training-sweep'])
    old=runner.run_benchmark
    def benchmark(cfg,**kwargs):
        rows,summary=old(cfg);rows['tof_mae_ns']=1.;rows['training_seconds']=1.
        return rows,summary
    monkeypatch.setattr(runner,'run_benchmark',benchmark);runner.main()
    assert len(pd.read_csv(out/'paper_results_raw.csv'))==8
    results=pd.read_csv(out/'paper_training_sensitivity_raw.csv');assert len(results)==10
    assert set(results.parameter)=={'reference','learning_rate','batch_size'}
