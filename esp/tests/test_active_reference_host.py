"""Host tests for actual active callback, OLED flush and DW1000 metric code.
Hardware interfaces are mocked; this is not an ESP32 cross-build or live RF test.
"""
from pathlib import Path
import subprocess
import tempfile
import pytest

ROOT=Path(__file__).resolve().parents[1]
BOARDS=[('anchor0',0),('anchor1',1),('anchor2',2),('tag',4)]

def compile_run(src):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'test.cpp'; p.write_text(src); exe=Path(d)/'test'
        subprocess.run(['g++','-std=c++11','-Wall','-Wextra',str(p),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)

@pytest.mark.parametrize('folder,node',BOARDS)
def test_active_peer_callbacks(folder,node):
    s=(ROOT/folder/'active.cpp').read_text()
    code=s[s.index('struct Reading '):s.index('bool permit()')]
    mock=r'''
#include <cassert>
#include <cstdint>
#include <cmath>
#include <cstring>
using byte=uint8_t;using std::isfinite;using std::isnan;
static uint32_t now=100;uint32_t millis(){return now;}
bool fixedBoot=true,sensingBoot=false;uint8_t selectedTag=NODE_ID;
int anchorSlot(int id){int n=0;for(int k:{0,1,2,4}){if(k==selectedTag)continue;if(k==id)return n;++n;}return -1;}
int shown=-1;float shownRange=0;void rememberDisplayRange(float z,int id){shown=id;shownRange=z;}void forgetDisplayPeer(int id){if(shown==id)shown=-1;}
struct DW1000Device{byte a[2]={1,0xA5};float z=3;byte* getByteShortAddress(){return a;}float getRange(){return z;}} dev;
struct {DW1000Device* d=&dev;DW1000Device* getDistantDevice(){return d;}} DW1000Ranging;
struct {int scalar=0,cir=0;void getActiveRxMetrics(float& a,float& b,float& c){++scalar;a=-70;b=-75;c=8;}bool activeCIR(float* p){++cir;for(int k=0;k<128;k++)p[k]=k;return true;}} DW1000;
'''
    main=r'''
int main(){int p=NODE_ID==0?1:0;int other=NODE_ID==2?4:2;dev.a[0]=p+1;int slot=anchorSlot(p);auto& r=readings[slot];
 onPeerFound(&dev);assert(peersFound==1);
 activeCaptureReport(dev.a);onRange();assert(r.seq==1&&r.online&&r.rx==-70&&r.fp==-75&&r.quality==8&&DW1000.scalar==1&&DW1000.cir==0&&shown==p);
 onRange();assert(r.seq==2&&isnan(r.rx)); // no duplicated pending capture
 activeCaptureReport(dev.a);now+=41;onRange();assert(r.seq==3&&isnan(r.rx));
 activeCaptureReport(dev.a);onPeerLost(&dev);assert(!r.online&&shown==-1&&peersLost==1&&!pendingCaptured);
 onPeerFound(&dev);activeCaptureReport(dev.a);onRange();assert(r.online&&r.seq==4&&r.rx==-70);
 byte unknown[]={4,0xA5};activeCaptureReport(unknown);assert(!pendingCaptured);
 activeCaptureReport(dev.a);dev.z=NAN;onRange();assert(r.seq==4&&!pendingCaptured);dev.z=3;
 fixedBoot=false;activeCaptureReport(dev.a);onRange();assert(r.seq==5&&isnan(r.rx)&&DW1000.cir==0&&DW1000.scalar==5);
 activeCaptureReport(dev.a);dev.a[0]=other+1;onRange();assert(readings[anchorSlot(other)].online&&isnan(readings[anchorSlot(other)].rx)&&!pendingCaptured);
 dev.a[0]=p+1;fixedBoot=true;activeCaptureReport(dev.a);onRange();assert(r.rx==-70&&DW1000.cir==0);fixedBoot=false;assert(!scalarProfile());
 sensingBoot=true;activeCaptureReport(dev.a);unsigned long seq=r.seq;onRange();assert(r.seq==seq);sensingBoot=false;
 selectedTag=p;dev.a[0]=p+1;activeCaptureReport(dev.a);assert(!pendingCaptured);onRange();assert(shown==p);onPeerLost(&dev);assert(shown==-1);
}
'''
    # Mock Arduino's uint32_t time and device classes; actual callback bodies above.
    compile_run(f'#define NODE_ID {node}\n#include <initializer_list>\n'+mock+code+main)

@pytest.mark.parametrize('folder,node',BOARDS)
def test_batched_scalar_metrics(folder,node):
    driver=ROOT/folder/'src/DW1000'; s=(driver/'DW1000.cpp').read_text()
    code=s[s.index('void DW1000Class::getActiveRxMetrics'):s.index('float DW1000Class::getReceiveQuality()')]
    mock=r'''
#include <cassert>
#include <cmath>
#include <cstring>
using byte=uint8_t;using std::isnan;
#define LEN_RX_FQUAL 8
#define LEN_RX_FINFO 4
#define LEN_FP_AMPL1 2
#define RX_FQUAL 0x12
#define RX_FINFO 0x10
#define RX_TIME 0x15
#define FP_AMPL1_SUB 7
#define NO_SUB 0xFF
#define TX_PULSE_FREQ_16MHZ 1
static int reads=0;static byte q[]={10,0,200,0,150,0,40,0},fr[]={0,0,0x40,0x12},fp1[]={100,0};
struct DW1000Class{int _pulseFrequency=0;void getActiveRxMetrics(float&,float&,float&);void readBytes(byte a,int off,byte* out,int n){++reads;if(a==RX_FQUAL){assert(off==NO_SUB&&n==8);memcpy(out,q,n);}else if(a==RX_FINFO){assert(off==NO_SUB&&n==4);memcpy(out,fr,n);}else{assert(a==RX_TIME&&off==7&&n==2);memcpy(out,fp1,n);}}};
'''
    main=r'''
float legacy(float num,float n,bool prf16){float a=prf16?113.77:121.74,c=prf16?2.3334:1.1667;float v=10.0*log10(num/(n*n))-a;if(v>-88)v+=(v+88)*c;return v;}
int main(){DW1000Class d;float rx,fp,quality;for(int p=0;p<2;p++){d._pulseFrequency=p;reads=0;d.getActiveRxMetrics(rx,fp,quality);assert(reads==3);assert(fabs(rx-legacy(40*131072.0f,292,p))<1e-5);assert(fabs(fp-legacy(100*100+200*200+150*150,292,p))<1e-5);assert(quality==20);}
 fr[2]=fr[3]=0;q[0]=0;d.getActiveRxMetrics(rx,fp,quality);assert(isnan(rx)&&isnan(fp)&&isnan(quality));}
'''
    compile_run(f'#include "{driver / "ActiveRxMetrics.h"}"\n'+mock+code+main)

def test_dirty_oled_retries_partial_page():
    s=(ROOT/'anchor0/active.cpp').read_text(); code=s[s.index('static void oledFlush()'):s.index('static uint8_t centerBig')]
    mock=r'''
#include <cassert>
#include <stdint.h>
#include <cstring>
#define OLED_W 128
#define OLED_PAGES 8
static uint8_t oledAddr=0x3c,fb[1024],sentFb[1024],sentPages=0;int writes=0,failAt=0;
bool oledCmd(uint8_t){return ++writes!=failAt;}
struct {void beginTransmission(uint8_t){}void write(uint8_t){}int endTransmission(){return ++writes==failAt;}} Wire;
'''
    main=r'''
int main(){oledFlush();assert(sentPages==255&&writes==88);oledFlush();assert(writes==88);fb[128]=1;oledFlush();assert(writes==99&&sentFb[128]==1);fb[128]=2;failAt=writes+5;oledFlush();assert(!(sentPages&2)&&sentFb[128]==1);failAt=0;oledFlush();assert(sentPages==255&&sentFb[128]==2);int old=writes;oledFlush();assert(old==writes);}
'''
    compile_run(mock+code+main)
