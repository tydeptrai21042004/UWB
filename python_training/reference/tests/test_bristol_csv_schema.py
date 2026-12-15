"""CSV schema tests with generated fixtures; no measured claims."""
import sys
from pathlib import Path
import pandas as pd
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from prepare_bristol_measured import read_bristol_chunks

@pytest.mark.parametrize('header', ['timestamp',' Timestamp ','TimeStamp','timestamp (ms)','Time_ms','\ufefftimestamp'])
def test_timestamp_header(tmp_path,header):
    p=tmp_path/'data.csv'; p.write_text(header+', CIR1 ,Tx_ID\n123456,1+2i,0\n123457,2+3i,1\n',encoding='utf-8')
    result=pd.concat(list(read_bristol_chunks(p,['timestamp','CIR1','Tx_ID'],chunksize=1)))
    assert list(result.timestamp)==[123456,123457]
    assert list(result.CIR1)==['1+2i','2+3i']
    assert list(result.Tx_ID)==[0,1]

def test_missing_timestamp_fails(tmp_path):
    p=tmp_path/'data.csv';p.write_text('unknown,CIR1\n1,1+2i\n')
    with pytest.raises(ValueError,match='actual CSV header'):
        list(read_bristol_chunks(p,['timestamp','CIR1']))

def test_ambiguous_timestamp_fails(tmp_path):
    p=tmp_path/'data.csv';p.write_text('timestamp,Time_ms,CIR1\n1,2,1+2i\n')
    with pytest.raises(ValueError,match='expected exactly one'):
        list(read_bristol_chunks(p,['timestamp','CIR1']))
