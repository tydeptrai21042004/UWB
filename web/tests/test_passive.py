import sys, tempfile, unittest, hashlib, json, subprocess, time, socket
from pathlib import Path
import numpy as np
import torch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from passive_model import PassiveModel, PassivePF, FILES, C
from passive_server import Gateway, IDS, PAIRS, BINS, GRID, WINDOW, BG_COUNT, PACKET
from uwb_tracking.models import PaperResidualCNN, UncertaintyFusionNet
from uwb_tracking.data import load_uwb_mat, subset_observations, prepare_inputs
from uwb_tracking.config import ExperimentConfig
from uwb_tracking.training import TrainedModel,predict_delays
G={'node_ids':list(IDS),'anchors':[[0,0],[6,0],[6,4],[0,4]],'bounds_xy':[[0,6],[0,4]]}
class Stub:
    # Geometry-known observation fixture; not a trained model.
    end=126.;manifest={'provenance':'synthetic','method':'fixture'}
    def predict(self,profiles,grid):
        return np.full(len(profiles),10.),np.full(len(profiles),1.),np.full((len(profiles),2),.5)
class Tests(unittest.TestCase):
    def fresh(self,g,now,offline=()):
        for i in IDS:
            if i not in offline: g.seen[i]=now
        return {p:np.arange(1,BINS+1,dtype=float) for p in PAIRS if not any(IDS[j] in offline for j in p)}
    def calibrated(self):
        g=Gateway(G,Stub());g.calibrate()
        for n in range(BG_COUNT): g.update(self.fresh(g,n),n)
        self.assertEqual(g.state['status'],'normal');return g
    def test_every_node_loss_and_recovery(self):
        for offline in IDS:
            with self.subTest(offline=offline):
                g=self.calibrated(); pf=g.pf
                g.update(self.fresh(g,30,[offline]),30);self.assertEqual(g.state['status'],'degraded');self.assertEqual(len(g.state['links']),3);self.assertEqual(len(g.state['online']),4);self.assertIsNotNone(g.state['position']);self.assertIs(g.pf,pf)
                for t in (31,32,33): g.update(self.fresh(g,t,[offline]),t);self.assertEqual(g.state['status'],'degraded')
                self.assertEqual(len(g.state['online']),3)
                for t in range(WINDOW-1): g.update(self.fresh(g,34+t),34+t);self.assertEqual(g.state['status'],'degraded')
                g.update(self.fresh(g,34+WINDOW-1),34+WINDOW-1);self.assertEqual(g.state['status'],'normal');self.assertEqual(len(g.state['links']),6)
    def test_multiple_failures_no_fabricated_position(self):
        g=self.calibrated();last=g.last;g.update(self.fresh(g,40,[0,4]),40);self.assertIsNone(g.state['position']);self.assertEqual(g.state['last_known'],last);g.update({},50);self.assertIsNone(g.state['position'])
    def test_calibration_and_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bg.npz';g=Gateway(G,Stub(),p);g.calibrate()
            for n in range(BG_COUNT-1): g.update(self.fresh(g,n),n);self.assertIsNone(g.state['position'])
            g.update(self.fresh(g,BG_COUNT),BG_COUNT);self.assertTrue(p.exists());g2=Gateway(G,Stub(),p);self.assertEqual(len(g2.bg),6);g2.calibrate();self.assertFalse(p.exists())
    def test_packet_sequence_and_duplicate(self):
        g=Gateway(G);addr=('127.0.0.1',9001);g.ingest(b'HELLO,1',addr,1);g.pending=(42,0,1);p=PACKET.pack(b'CIR1',42,0,1,BINS,*([1.]*BINS));self.assertIsNone(g.ingest(p,('127.0.0.2',9001),1));self.assertIsNone(g.ingest(PACKET.pack(b'CIR1',41,0,1,BINS,*([1.]*BINS)),addr,1));self.assertIsNotNone(g.ingest(p,addr,1));self.assertIsNone(g.ingest(p,addr,1))
    def test_model_checkpoint_parity_and_hash(self):
        torch.set_num_threads(1);torch.manual_seed(11)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);L=256;start=0.;end=35.;step=end/(L-1);nets=[PaperResidualCNN(L),PaperResidualCNN(L),UncertaintyFusionNet()];models=[]
            for i,(name,net,kind) in enumerate(zip(FILES,nets,['paper_cir','paper_var','fusion'])):
                m=dict(name=name,input_kind=kind,input_length=L,delay_start_ns=start,delay_max_ns=end,delay_step_ns=step,scale_multiplier=1.2,validation_mae_ns=.5+i*.1,state_dict=net.state_dict());torch.save(m,p/name);models.append(TrainedModel(name,net,kind,end,start,step,L,1,0,4,1.2,0,.5+i*.1,0,0))
            manifest=dict(method='U-FusePF',format=1,provenance='synthetic',indexing='corrected',min_scale_fraction=.004,sha256={n:hashlib.sha256((p/n).read_bytes()).hexdigest() for n in FILES});(p/'manifest.json').write_text(json.dumps(manifest));self.assertRaises(ValueError,PassiveModel,p);model=PassiveModel(p,True)
            data=load_uwb_mat(Path(__file__).resolve().parents[2]/'python_training/reference/data/uwb_demo_input.mat');obs=subset_observations(data,np.array([0,1]));prep=prepare_inputs(data,obs,L);cfg=ExperimentConfig();cfg.device='cpu';cfg.model.input_length=L
            profiles=np.stack([obs.cir_dynamic,np.broadcast_to(data.cir_background,obs.cir_dynamic.shape),obs.var_dynamic,np.broadcast_to(data.var_background,obs.var_dynamic.shape)],axis=2).reshape(-1,4,len(data.delay_grid_ns));d,s,w=model.predict(profiles,data.delay_grid_ns)
            dc,_,_,_=predict_delays(models[0],prep,cfg);dv,_,_,_=predict_delays(models[1],prep,cfg);_,local,q,_=predict_delays(models[2],prep,cfg);weight=np.stack([q['gate_cir'],q['gate_var']],1)*model.prior;weight/=weight.sum(1,keepdims=True)
            np.testing.assert_allclose(w,weight,rtol=1e-5,atol=1e-6);np.testing.assert_allclose(d,weight[:,0]*dc+weight[:,1]*dv,rtol=1e-5,atol=1e-6);np.testing.assert_allclose(s,np.sqrt(local**2+(.25*abs(dc-dv))**2),rtol=1e-5,atol=1e-6)
            sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'python_training'))
            from publish_passive import publish
            published=publish(p,p/'published','synthetic','corrected',.004); PassiveModel(published,True)
            self.assertRaises(ValueError,publish,p,p/'bad','synthetic')
            (p/FILES[0]).write_bytes(b'wrong');self.assertRaises(ValueError,PassiveModel,p,True)
    def test_geometry_rejects_collinear_surviving_nodes(self):
        self.assertRaises(ValueError,Gateway,dict(G,anchors=[[0,0],[1,0],[2,0],[0,2]]))
if __name__=='__main__':unittest.main()
