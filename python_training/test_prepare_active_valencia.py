"""Artificial unit-test fixtures only; never used as training data."""
import json, tempfile, unittest, zipfile
from pathlib import Path
import numpy as np
import prepare_active_valencia as v


def packet(distance,anchor=1):
    tof=round(distance/(v.DTU*v.C)); delay=1000000
    t1=100000; t2=200000+tof; t3=t2+delay; t4=t1+2*tof+delay; t5=t4+delay; t6=t3+2*tof+delay
    a=[0]*1016; a[100]=20; a[101]=10
    return dict(Anc=anchor,t1=t1,t2=t2,t3=t3,t4=t4,t5=t5,t6=t6,fp_ind=100*64+32,CIR_R=a,CIR_I=[0]*1016)


class TestValencia(unittest.TestCase):
    def test_range_and_rollover(self):
        r=packet(3.8)
        self.assertAlmostEqual(v.measured_range(r),3.8,places=2)
        for k in ('t1','t4','t5'): r[k]=(r[k]+v.MASK-150000)&v.MASK
        self.assertAlmostEqual(v.measured_range(r),3.8,places=2)
    def test_alignment_and_invalid(self):
        r=packet(2);p=v.aligned_cir(r)
        self.assertEqual(len(p),128);self.assertEqual(max(p),1)
        r['fp_ind']=1000*64
        with self.assertRaises(ValueError):v.aligned_cir(r)
    def test_conversion(self):
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'fixture.zip';out=Path(d)/'windows.jsonl'
            with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED) as a:
                a.writestr('data/GroundTruth/anchors.csv','id,x,y,z\nA1,0,0,0\nA2,1,0,0\nA3,0,1,0\n')
                a.writestr('data/GroundTruth/points.csv','id,x,y,z\n'+''.join(f'{i},{i/10+2},2,0\n' for i in range(12)))
                for dist in [1,2,4]: a.writestr(f'data/dw1000/calibration_anc0/serial_idA0_{dist}m.txt','\n'.join(json.dumps(packet(dist+.8,0)) for _ in range(8)))
                for i in range(12):
                    lines=[]
                    for anc,(x,y) in enumerate([(0,0),(1,0),(0,1)],1):
                        r=packet(float(np.hypot(i/10+2-x,2-y))+.8,anc)
                        lines.extend([json.dumps(r)]*64)
                    a.writestr(f'data/dw1000/lab/serial_id{i}.txt','\n'.join(lines))
            v.convert(z,out,1000)
            rows=[json.loads(s) for s in out.read_text().splitlines()]; splits={}
            for r in rows:
                self.assertEqual(splits.setdefault(r['session'],r['split']),r['split']);self.assertEqual(len(r['cir_window']),8);self.assertAlmostEqual(r['range_m']-r['truth_m'],.8,places=2)
            audit=json.loads(out.with_suffix('.audit.json').read_text());self.assertEqual(len(audit['counts']),9);self.assertEqual(audit['window_stride_packets'],8);self.assertGreaterEqual(min(audit['counts'].values()),20)
    def test_sparse_real_window_policy(self):
        # Artificial regression fixture: nonoverlap cannot reach 20 per split;
        # sliding windows preserve the same eight distinct consecutive packet rows.
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'fixture.zip';out=Path(d)/'windows.jsonl'
            with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED) as a:
                a.writestr('data/GroundTruth/anchors.csv','ID ancla;X (cm);Y (cm);Z (cm)\nA1;0;0;0\nA2;100;0;0\nA3;0;100;0\n')
                a.writestr('data/GroundTruth/points.csv','ID punto;X (cm);Y (cm);Z (cm)\n'+''.join(f'{i};{200+i*10};200;0\n' for i in range(12)))
                for dist in [1,2,4]: a.writestr(f'data/dw1000/calibration_anc0/serial_idA0_{dist}m.txt','\n'.join(json.dumps(packet(dist+.8,0)) for _ in range(8)))
                a.writestr('data/dw1000/corridor/serial_id999.txt','')
                for i in range(12):
                    lines=[]
                    for anc,(x,y) in enumerate([(0,0),(1,0),(0,1)],1):
                        for j in range(20):
                            r=packet(float(np.hypot(i/10+2-x,2-y))+.8,anc)
                            r['Num']=j
                            r['CIR_R'][101]=j+1
                            lines.append(json.dumps(r))
                    a.writestr(f'data/dw1000/lab/serial_id{i}.txt','\n'.join(lines))
            v.convert(z,out)
            audit=json.loads(out.with_suffix('.audit.json').read_text())
            self.assertEqual(audit['window_stride_packets'],1)
            self.assertEqual(audit['skips']['empty_capture'],1)
            self.assertTrue(audit['overlapping_windows'])
            self.assertEqual(len(audit['counts']),9)
            self.assertGreaterEqual(min(audit['counts'].values()),20)
            sessions={}; keys=set()
            for line in out.read_text().splitlines():
                r=json.loads(line)
                self.assertEqual(sessions.setdefault(r['session'],r['split']),r['split'])
                key=(r['source_file'],r['source_row'],r['source_anchor'])
                self.assertNotIn(key,keys); keys.add(key)
                self.assertEqual(len(r['cir_window']),8)
                self.assertAlmostEqual(r['range_m']-r['truth_m'],.8,places=2)
    def test_repair_whitespace(self):
        self.assertEqual(v.record('{"CIR_I":[1,2}   '),{'CIR_I':[1,2]})
    def test_reject_small_dataset(self):
        with self.assertRaises(ValueError):v.assign({(1,2):[{'anchor':0}]})

if __name__=='__main__':unittest.main()
