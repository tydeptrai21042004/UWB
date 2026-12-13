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
    def test_scenario_duplicate_anchor_id(self):
        # Reproduces the exact headers and duplicate ID failure from the real log.
        # Geometry values and packets below are artificial test fixtures.
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'fixture.zip';out=Path(d)/'windows.jsonl'
            with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED) as a:
                a.writestr('data/GroundTruth/anchors.csv','id,x,y,orientation,height,scenario\n'+''.join(f'{anc},{x+offset},{y},0,1,{scene}\n' for scene,offset in [('lab',0),('corridor',10)] for anc,(x,y) in enumerate([(1,1),(0,0),(1,0),(0,1)])))
                a.writestr('data/GroundTruth/points.csv','id,x,y,orientation,height,scenario\n'+''.join(f'{i},{i/10+2+offset},2,0,1,{scene}\n' for scene,offset in [('lab',0),('corridor',10)] for i in range(12)))
                for dist in [1,2,4]: a.writestr(f'data/dw1000/calibration_anc0/serial_idA0_{dist}m.txt','\n'.join(json.dumps(packet(dist+.8,0)) for _ in range(8)))
                for scene in ['lab','corridor']:
                    for i in range(12):
                        lines=[]
                        for anc,(x,y) in enumerate([(0,0),(1,0),(0,1)],1):
                            r=packet(float(np.hypot(i/10+2-x,2-y))+.8,anc)
                            lines.extend([json.dumps(r)]*32)
                        a.writestr(f'data/dw1000/{scene}/serial_id{i}.txt','\n'.join(lines))
            v.convert(z,out)
            rows=[json.loads(line) for line in out.read_text().splitlines()]
            self.assertEqual({r['source_scenario'] for r in rows},{'lab','corridor'})
            for r in rows: self.assertAlmostEqual(r['range_m']-r['truth_m'],.8,places=2)
            with zipfile.ZipFile(z) as a:
                anchors=v.table(a,'data/GroundTruth/anchors.csv','anchors')
                self.assertNotEqual(anchors['lab',0].tolist(),anchors['corridor',0].tolist())
                with self.assertRaises(ValueError): v.lookup(anchors,'unknown',0,'anchor')
    def test_real_header_mixed_dimensions(self):
        # Exact headers and anchor coordinates from the user's real log.
        # Point positions and packet values are artificial regression fixtures.
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'fixture.zip';out=Path(d)/'windows.jsonl'
            geometry={'lab':[(-.56,2.042,1.5),(-.516,7.761,1.5),(8.02,2.013,1.),(8.029,7.779,1.5)],'corridor':[(-20,-.6,1.5),(-20,1.2,1.5),(40,-.6,1.5),(40,1.175,1.5)]}
            positions=[(scene,base+i, (2+i*.3 if scene=='lab' else -10+i*2), (4 if scene=='lab' else .4)) for scene,base in [('lab',150),('corridor',1)] for i in range(12)]
            with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED) as a:
                a.writestr('data/GroundTruth/anchors.csv','id,x,y,orientation,height,scenario\n'+''.join(f'{anc},{x},{y},0,{h},{scene}\n' for scene,coords in geometry.items() for anc,(x,y,h) in enumerate(coords)))
                a.writestr('data/GroundTruth/points.csv','id,x,y,orientation,type\n'+''.join(f'{i},{x},{y},0,LOS\n' for scene,i,x,y in positions))
                for dist in [1,2,4]: a.writestr(f'data/dw1000/calibration_anc0/serial_idA0_{dist}m.txt','\n'.join(json.dumps(packet(dist+.8,0)) for _ in range(8)))
                for scene,i,x,y in positions:
                    lines=[]
                    for anc in (1,2,3):
                        ax,ay,h=geometry[scene][anc]
                        for j in range(20):
                            r=packet(float(np.hypot(x-ax,y-ay))+.8,anc)
                            r['Num']=j;r['CIR_R'][101]=j+1;lines.append(json.dumps(r))
                    a.writestr(f'data/dw1000/{scene}/serial_id{i}.txt','\n'.join(lines))
            v.convert(z,out)
            audit=json.loads(out.with_suffix('.audit.json').read_text()); self.assertEqual(audit['target_geometry'],'horizontal_xy'); self.assertEqual(audit['geometry_dimensions'],2)
            self.assertEqual(len(audit['counts']),9); self.assertGreaterEqual(min(audit['counts'].values()),20)
            sessions={}
            for line in out.read_text().splitlines():
                r=json.loads(line);self.assertEqual(r['target_geometry'],'horizontal_xy'); self.assertEqual(sessions.setdefault(r['session'],r['split']),r['split']);self.assertAlmostEqual(r['range_m']-r['truth_m'],.8,places=2)
                self.assertEqual(np.asarray(r['cir_window']).shape,(8,128))
    def test_geometry_distance_policy(self):
        self.assertEqual(v.ground_truth_distance([3,4],[0,0,12]),(5.0,'horizontal_xy'))
        self.assertEqual(v.ground_truth_distance([3,4,12],[0,0,0]),(13.0,'euclidean_3d'))
        with self.assertRaises(ValueError): v.ground_truth_distance([1],[0,0,0])

    def test_conflicting_same_scenario_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'fixture.zip'
            with zipfile.ZipFile(z,'w') as a:
                a.writestr('anchors.csv','id,x,y,orientation,height,scenario\n0,0,0,0,1,lab\n0,1,0,0,1,lab\n')
            with zipfile.ZipFile(z) as a:
                with self.assertRaisesRegex(ValueError,'Ambiguous anchors'): v.table(a,'anchors.csv','anchors')
    def test_repair_whitespace(self):
        self.assertEqual(v.record('{"CIR_I":[1,2}   '),{'CIR_I':[1,2]})
    def test_reject_small_dataset(self):
        with self.assertRaises(ValueError):v.assign({(1,2):[{'anchor':0}]})

if __name__=='__main__':unittest.main()
