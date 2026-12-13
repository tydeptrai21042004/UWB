"""Fixture only: exercises the documented raw ZIP shape, never claims real download."""
import csv,io,json,tempfile,unittest,zipfile
from pathlib import Path
from prepare_active_public import convert,packet,header_layout

FIELDS='TAG_ID ANCHOR_ID X_TAG Y_TAG Z_TAG X_ANCHOR Y_ANCHOR Z_ANCHOR NLOS RANGE FP_INDEX RSS RSS_FP FP_POINT1 FP_POINT2 FP_POINT3 STDEV_NOISE CIR_POWER MAX_NOISE RXPACC CHANNEL_NUMBER FRAME_LENGTH PREAMBLE_LENGTH BITRATE PRFR PREAMBLE_CODE CIR'.split()
class TestPublic(unittest.TestCase):
    def test_alignment_and_ground_truth(self):
        row=['T','A1','3','4','0','0','0','0','false','5.2','100.5']+['0']*9+['5']+['0']*5+[f'{k+1}+0j' for k in range(1016)]
        z,y,c=packet(row,0);self.assertAlmostEqual(y,5);self.assertEqual(z,5.2);self.assertEqual(len(c),128);self.assertAlmostEqual(c[0],101.5/228.5);self.assertAlmostEqual(c[-1],1)
        with self.assertRaises(ValueError):packet(row[:50],0)
    def test_missing_range_header(self):
        missing=FIELDS[:9]+FIELDS[10:]
        self.assertEqual(header_layout(missing),(0,'range_header_omitted'))
        self.assertEqual(header_layout(FIELDS),(0,'complete'))
        self.assertEqual(header_layout(['']+missing),(1,'range_header_omitted'))
        with self.assertRaises(ValueError):header_layout(missing[:10]+missing[11:])
    def test_zip_grouping(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);z=p/'data.zip';out=p/'data.jsonl'
            with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED) as arc:
                for env in (0,2,3):
                    for a in (1,2,3):
                        text=io.StringIO();text.write('version\n');w=csv.writer(text);w.writerow(FIELDS if env==2 else FIELDS[:9]+FIELDS[10:])
                        for i in range(160):w.writerow(['T',f'A{a}','3','4','0','0','0','0','false','5.2','100.5']+['0']*9+['5']+['0']*5+[f'{k+i+1}+0j' for k in range(1016)])
                        arc.writestr(f'data_set/raw_data/location{env}/data/3_4_0/ch5_A{a}.csv',text.getvalue())
            convert(z,out,20);rows=[json.loads(l) for l in out.read_text().splitlines()];self.assertEqual(len(rows),180);self.assertEqual({r['split'] for r in rows},{'train','val','test'});self.assertTrue(all(len(r['cir_window'])==8 for r in rows));self.assertTrue(out.with_suffix('.audit.json').exists());self.assertTrue(all(r['range_m']==5.2 and r['truth_m']==5.0 for r in rows));self.assertEqual(json.loads(out.with_suffix('.audit.json').read_text())['header_layouts'],{'complete':3,'range_header_omitted':6})
if __name__=='__main__':unittest.main()
