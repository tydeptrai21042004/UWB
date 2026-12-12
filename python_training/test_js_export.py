import sys, tempfile, json, subprocess, os
from pathlib import Path
import numpy as np, torch
root=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(root/'python_training'))
from passive_model import PassiveModel,FILES
from uwb_tracking.models import PaperResidualCNN,UncertaintyFusionNet
from export_js import export
from publish_passive import publish
torch.manual_seed(11);torch.set_num_threads(1);rng=np.random.default_rng(42)
with tempfile.TemporaryDirectory() as d:
 p=Path(d);L=256;end=35.;nets=[PaperResidualCNN(L),PaperResidualCNN(L),UncertaintyFusionNet()]
 for i,(name,net,kind) in enumerate(zip(FILES,nets,['paper_cir','paper_var','fusion'])):
  if i<2:
   with torch.no_grad(): net.head[2].bias.fill_(70+i*10);net.input_mean.copy_(torch.rand_like(net.input_mean)*.1)
  torch.save(dict(input_kind=kind,input_length=L,delay_start_ns=0.,delay_max_ns=end,delay_step_ns=end/(L-1),scale_multiplier=1.2,validation_mae_ns=.5+i*.1,state_dict=net.state_dict(),paper_indexing_mode='corrected',min_scale_fraction=.004),p/name)
 publish(p,p/'pt','synthetic'); export(p,p/'js','synthetic'); model=PassiveModel(p/'pt',True)
 grid=np.arange(128)*1e9/998.4e6; profiles=rng.uniform(0,100,(12,4,128));d,s,w=model.predict(profiles,grid)
 inp=p/'in.json';inp.write_text(json.dumps({'profiles':profiles.tolist(),'grid':grid.tolist()}))
 code=f"import {{loadModel,predict}} from '{root}/web/lib/passive-js.mjs';import {{readFileSync}} from 'node:fs';const m=loadModel('{p}/js',true),a=JSON.parse(readFileSync('{inp}'));console.log(JSON.stringify(a.profiles.map(x=>predict(m,x,a.grid))));"
 a=json.loads(subprocess.check_output(['node','--input-type=module','-e',code]));
 for name,ref,val in [('delay',d,[x['delay'] for x in a]),('scale',s,[x['scale'] for x in a]),('weights',w,[x['weights'] for x in a])]:
  print(name,'max_abs_error',np.max(np.abs(ref-val)));np.testing.assert_allclose(ref,val,rtol=1e-5,atol=2e-6)
 # Isolate test deployment files in a temporary working directory.
 import shutil
 stage=p/'deploy';(stage/'weights').mkdir(parents=True);shutil.copytree(p/'js',stage/'weights/js');shutil.copy(root/'web/passive_geometry.json',stage/'passive_geometry.json')
 code=f"""import assert from 'node:assert/strict';import {{readFileSync}} from 'node:fs';import {{handle,info}} from '{root}/web/lib/passive-api.mjs';import {{PAIRS}} from '{root}/web/lib/passive-pf.mjs';const profiles=JSON.parse(readFileSync('{inp}')).profiles[0];const all=PAIRS.map((_,pair)=>({{pair,profiles}}));assert(info().ready);let s=handle({{links:all}});assert.equal(s.status,'normal');for(let i=0;i<4;i++){{let links=all.filter(l=>!PAIRS[l.pair].includes(i));let d=handle({{links,pf:s.pf}});assert.equal(d.status,'degraded');assert.equal(d.links.length,3);assert(d.position.every(Number.isFinite));assert.equal(handle({{links:all,pf:d.pf}}).status,'normal');}}assert.equal(handle({{links:[all[0]],pf:s.pf}}).position,null);assert.throws(()=>handle({{links:[all[0],all[0]]}}));console.log('All four loss/recovery cases and invalid/insufficient link checks passed');"""
 subprocess.run(['node','--input-type=module','-e',code],cwd=stage,env={**os.environ,'ALLOW_SYNTHETIC':'1'},check=True)
