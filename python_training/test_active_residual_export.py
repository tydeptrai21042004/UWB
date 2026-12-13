"""Small nondeployable active training/export test, including Node parity."""
import json, tempfile, subprocess
from pathlib import Path
import numpy as np
import torch
import train_active_cnn as a

def main():
    torch.set_num_threads(2);rng=np.random.default_rng(17);root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);data=p/'windows.jsonl';rows=[]
        for split in ('train','val','test'):
            for i in range(3):
                for k in range(20):
                    y=float(rng.uniform(1,6));bias=float(rng.uniform(-.2,.6));w=rng.random((8,128))*.1;w[:,0]+=1;w[:,10:30]+=max(bias,0)
                    rows.append(dict(split=split,session=split,anchor_id=i,measured_m=y+bias,true_m=y,cir_window=w.tolist(),source="10.5281/zenodo.22690295",target_geometry="horizontal_xy"))
        data.write_text('\n'.join(map(json.dumps,rows))+'\n');out=p/'weights'
        a.train([data],out,epochs=1,batch=16,device='cpu',smoke=True,source='valencia')
        assert json.loads((out/'report.json').read_text())['target_geometry']=='horizontal_xy'
        assert json.loads((out/'model.json').read_text())['target_geometry']=='horizontal_xy'
        c=torch.load(out/'checkpoint.pt',map_location='cpu',weights_only=True);nets=[a.PaperResidualCNN(500) for _ in range(2)];f=a.UncertaintyFusionNet(a.MIN_SCALE)
        for n,s in zip([*nets,f],c['networks']):n.load_state_dict(s);n.eval()
        rows=rows[-6:];expected=[]
        with torch.no_grad():
            for r in rows:
                x=torch.tensor(a.features(r['cir_window']))[None];z=torch.tensor([r['measured_m']]);d=a.corrected(nets,x,z);m,s,w=a.combine(d,f(a.fusion_input(x)),torch.tensor(c['prior']));expected.append([m.item(),s.item(),*w[0].tolist()])
        js="""import {loadActive,predictActive} from './web/lib/active-cnn.mjs';import {readFileSync} from 'node:fs';const dir=new URL(process.argv[1]);let rejected=false;try{loadActive(dir)}catch{rejected=true};if(!rejected)throw Error('smoke accepted');const m=loadActive(dir,true);const rows=JSON.parse(readFileSync(0,'utf8'));console.log(JSON.stringify(rows.map(r=>{let o=predictActive(m,r.cir_window,r.measured_m);return [o.distance_m,o.scale_m,...o.weights]})));"""
        actual=json.loads(subprocess.check_output(['node','--input-type=module','-e',js,out.as_uri()+'/'],cwd=root,input=json.dumps(rows).encode()));err=np.max(np.abs(np.asarray(expected)-np.asarray(actual)),axis=0);print('max mean/scale/gate errors:',err);assert max(err)<1e-4
if __name__=='__main__':main()
