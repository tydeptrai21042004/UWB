"""Unit/integration tests with temporary fixtures only; never treated as real data."""
import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from dataset import fetch_recording, parse_recording, load_public, RECORDINGS
from export import compact, encoded
from train_active import LINKS, fit_model, train_public, train_local, corrected, static_triplets
import fusion


def fixture_csv(path, n=60, offset=.12):
    path.parent.mkdir(parents=True, exist_ok=True)
    anchors = [(0, 0), (6, 0), (0, 4), (6, 4), (3, 5)]
    with path.open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['tag_x', 'tag_y', 'anchor_x', 'anchor_y', 'range', 'nlos'] + [f'field{i}' for i in range(18)])
        for i in range(n):
            ax, ay = anchors[i % len(anchors)]
            d = np.hypot(2 - ax, 1.5 - ay)
            writer.writerow([2, 1.5, ax, ay, d + offset + .015 * np.sin(i), i % 2] + [0] * 18)


class TrainingTests(unittest.TestCase):
    def test_parser(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'a.csv'; fixture_csv(p)
            a, report = parse_recording(p, 60)
            self.assertEqual(a.shape, (60, 7)); self.assertEqual(report['locations'], 5)
            self.assertEqual(report['nlos'], 30); self.assertEqual(len(report['sha256']), 64)
            self.assertTrue(np.allclose(a[:, 5], np.hypot(a[:, 0]-a[:, 2], a[:, 1]-a[:, 3])))

    def test_truncated_or_html_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'a.csv'; fixture_csv(p)
            with self.assertRaises(ValueError): parse_recording(p, 61)
            p.write_text('<html>error</html>')
            with self.assertRaises(ValueError): parse_recording(p, 60)

    def test_download_and_offline_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'source.csv'; fixture_csv(p)
            payload = p.read_bytes()
            class Response(io.BytesIO):
                headers = {'Content-Length': str(len(payload))}
            with patch('dataset.urlopen', return_value=Response(payload)) as mock:
                data, info = fetch_recording(Path(tmp) / 'cache', 'test/a.csv', 60)
                self.assertEqual(mock.call_count, 1)
            with patch('dataset.urlopen', side_effect=AssertionError('unexpected network')):
                cached, cached_info = fetch_recording(Path(tmp) / 'cache', 'test/a.csv', 60, offline=True)
            np.testing.assert_array_equal(data, cached); self.assertEqual(info, cached_info)

    def test_download_failure_no_partial_or_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch('dataset.urlopen', side_effect=OSError('offline')) as mock, patch('dataset.time.sleep'):
            with self.assertRaises(RuntimeError): fetch_recording(Path(tmp), 'test/a.csv', 60)
            self.assertEqual(mock.call_count, 3); self.assertFalse(list(Path(tmp).rglob('*.csv*')))

    def test_public_split_contract(self):
        self.assertEqual(len(set(p for p, _ in RECORDINGS.values())), 3)
        self.assertEqual(sum(n for _, n in RECORDINGS.values()), 13400)
        self.assertTrue(RECORDINGS['test'][0].startswith('dataset2/'))

    def test_fit_and_test_model(self):
        x = np.linspace(1, 8, 200); y = x - .15 - .02 * x
        a = np.column_stack((x, y)); m, selection = fit_model(a[:100], a[100:])
        self.assertLess(np.mean(abs(corrected(x, m)-y)), 1e-5)
        self.assertEqual(selection['selected'], 'affine')
        self.assertGreaterEqual(m['scale_m'], .025)

    def test_validation_can_select_identity(self):
        x = np.linspace(1, 8, 100)
        m, report = fit_model(np.column_stack((x, x-.4)), np.column_stack((x, x)))
        self.assertEqual(report['selected'], 'identity'); self.assertEqual(m['bias'], [0., 0.])

    def test_shared_weights_and_static_three_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = {}
            for split in ('train','val','test'):
                p = Path(tmp) / (split+'.csv'); fixture_csv(p); data[split], _ = parse_recording(p, 60)
            weights, report = train_public(data, {}, 42)
            self.assertEqual(weights['anchor_ids'], [0,1,2]); self.assertEqual(weights['tag_id'], 4)
            self.assertEqual(set(weights['models']), set(LINKS))
            self.assertEqual(len({json.dumps(v) for v in weights['models'].values()}), 1)
            self.assertLess(report['test']['corrected_mae_m'], report['test']['raw_mae_m'])
            self.assertEqual(report['static_three_anchor_test']['triplets'], 300)

    def test_local_session_leakage_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'a.csv'; p.write_text('split,session,link,measured_m,true_m\ntrain,s,0-4,3,3\ntest,s,0-4,3,3\n')
            with self.assertRaisesRegex(ValueError, 'Session leakage'): train_local(p)

    def test_local_per_link_fit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'a.csv'
            with p.open('w', newline='') as f:
                w = csv.writer(f); w.writerow(['split','session','link','measured_m','true_m'])
                for split in ('train','val','test'):
                    for j, link in enumerate(LINKS):
                        for i in range(40):
                            x = 1+i/10; w.writerow([split,split,link,x+.08+j*.02,x])
            m, r = train_local(p); self.assertEqual(len(r['links']), 6)
            self.assertNotEqual(m['models']['0-1']['bias'], m['models']['2-4']['bias'])
            self.assertEqual(m['provenance'], 'measured-user-supplied')

    def test_fusion_uncertainty_and_validation_prior(self):
        x=np.linspace(1,8,200); y=x-.1-.03*x
        model, report=fusion.fit(np.column_stack((x,y)),np.column_stack((x,y)))
        d,s,q=fusion.predict(np.array([2.,5.,30.]),model)
        self.assertAlmostEqual(sum(model['prior']),1.)
        self.assertGreater(model['prior'][1],model['prior'][0])
        self.assertTrue(np.all(s>0)); self.assertTrue(np.all((q>=0)&(q<=1)))
        self.assertLess(q[-1],q[1])
        self.assertLess(abs(d[1]-(5-.1-.15)),.02)

    def test_fixed_only_compact_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'fixed.csv'
            with p.open('w', newline='') as f:
                w = csv.writer(f); w.writerow(['split','session','link','measured_m','true_m','condition'])
                for split in ('train','val','test'):
                    for j, link in enumerate(LINKS[3:]):
                        for i in range(40):
                            x=1+i/10; w.writerow([split,split,link,x+.08+j*.02,x,'LOS'])
            m, r = train_local(p, fused=True, geometry='fixed')
            out, report = compact(m)
            self.assertEqual(out['supported_links'], list(LINKS[3:]))
            self.assertEqual(report['bytes'],len(encoded(out)))
            self.assertLessEqual(report['max_sampled_difference']['distance_m'],.0001)
            self.assertIn('LOS',r['links']['0-4']['test_by_condition'])
            for link,original in m['models'].items():
                x=np.linspace(.04,99.9,1000)
                new=out['link_overrides'].get(link,out['shared_model'])
                self.assertLessEqual(np.max(abs(fusion.predict(x,original)[0]-fusion.predict(x,new)[0])),.0001)

    def test_cli_failure_does_not_overwrite_weights(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'active.json'; p.write_text('existing')
            r = subprocess.run([sys.executable, str(Path(__file__).with_name('train_active.py')), '--offline', '--cache', tmp, '--output', str(p), '--report', str(Path(tmp)/'report.json')], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0); self.assertEqual(p.read_text(), 'existing')
            self.assertIn('Missing offline dataset', r.stderr)

    def test_cli_public_cache_export_and_node_inference(self):
        # Use a tiny temporary test cache with the publisher's row counts.
        # These synthetic fixtures are for implementation testing, not dataset evidence.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for relative, n in RECORDINGS.values(): fixture_csv(root/relative, n)
            p = root/'active.json'; report = root/'report.json'
            r = subprocess.run([sys.executable, str(Path(__file__).with_name('train_active.py')), '--offline', '--cache', tmp, '--output', str(p), '--report', str(report)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            m = json.loads(p.read_text()); self.assertEqual(m['provenance'], 'measured-public-ewine')
            self.assertEqual(json.loads(report.read_text())['weight_bytes'], p.stat().st_size)
            self.assertEqual(m['format'], 3)
            self.assertLess(p.stat().st_size, 1000)
            self.assertLess(p.stat().st_size, 10000)
            # Real runtime compatibility with the unchanged TypeScript engine.
            import shutil
            if shutil.which('node'):
                uri = (Path(__file__).resolve().parent.parent/'web/lib/engine.ts').as_uri()
                code = f"import {{Model}} from {json.dumps(uri)};import {{readFileSync}} from 'node:fs';const m=new Model(JSON.parse(readFileSync({json.dumps(str(p))},'utf8'))); console.log(JSON.stringify(m.predict(0,4,3.2)));"
                r = subprocess.run(['node','--experimental-strip-types','--input-type=module','-e',code],capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                pred=json.loads(r.stdout); expected=fusion.predict(np.array([3.2]),m['shared_model'])
                for key, value in zip(('d','s','q'),expected):
                    self.assertAlmostEqual(pred[key], value[0], places=12)


if __name__ == '__main__':
    unittest.main()
