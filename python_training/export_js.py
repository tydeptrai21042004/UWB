"""Export original trained U-FusePF checkpoints to portable float32 JSON; no retraining."""
import argparse, base64, hashlib, json, sys, tempfile
from pathlib import Path
import numpy as np
from publish_passive import publish
ROOT=Path(__file__).resolve().parents[1]
from passive_model import PassiveModel

def export(source, output, provenance, indexing=None, min_scale_fraction=None):
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        publish(source,Path(d)/'pt',provenance,indexing,min_scale_fraction)
        m=PassiveModel(Path(d)/'pt',allow_synthetic=True)
        nets=[]
        for net in m.networks:
            tensors={}
            for name,t in net.state_dict().items():
                if name.endswith('num_batches_tracked'): continue
                a=np.asarray(t.detach().cpu(),dtype='<f4')
                tensors[name]={'shape':list(a.shape),'f32':base64.b64encode(a.tobytes()).decode('ascii')}
            nets.append(tensors)
        obj={'format':'ufusepf-js-f32-v1','method':'U-FusePF','provenance':provenance,'length':m.length,'start':m.start,'end':m.end,'step':m.step,'offset':m.offset,'prior':m.prior.tolist(),'mult':m.mult,'min_scale_fraction':m.manifest['min_scale_fraction'],'networks':nets}
        data=json.dumps(obj,separators=(',',':'),allow_nan=False).encode()
        (output/'model.json.tmp').write_bytes(data); (output/'model.json.tmp').replace(output/'model.json')
        (output/'manifest.json.tmp').write_text(json.dumps({'format':obj['format'],'method':obj['method'],'provenance':provenance,'sha256':hashlib.sha256(data).hexdigest()},indent=2)+'\n'); (output/'manifest.json.tmp').replace(output/'manifest.json')
    return output
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('checkpoint_dir',type=Path);p.add_argument('--provenance',choices=['synthetic','measured'],required=True);p.add_argument('--indexing',choices=['corrected','repository']);p.add_argument('--min-scale-fraction',type=float);p.add_argument('--output',type=Path,default=ROOT/'web/weights/js');a=p.parse_args(); print(export(a.checkpoint_dir,a.output,a.provenance,a.indexing,a.min_scale_fraction))
