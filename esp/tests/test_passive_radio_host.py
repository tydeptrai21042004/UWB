#!/usr/bin/env python3
"""Compile actual passive service/transition functions against a fake DW1000.
Does not compile the Arduino sketch or model analog RF/SPI timing.
"""
from pathlib import Path
import subprocess, tempfile
root=Path(__file__).resolve().parents[1]
s=(root/'anchor0/firmware.cpp').read_text()
for folder,node in [('anchor1',1),('anchor2',2),('tag',4)]:
    assert (root/folder/'firmware.cpp').read_text().replace(f'#define NODE_ID {node}', '#define NODE_ID 0',1)==s
core=s[s.index('enum RadioPhase'):s.index('// Read accumulator')]
service=s[s.index('static void serviceRadio()'):s.index('// Browser-origin restrictions')]
header=r'''
#include <cstdint>
#include <cstring>
#include <cassert>
#include <cstdio>
using byte=uint8_t;
#define NODE_ID 0
#define PIN_SS 27
#define PIN_IRQ 34
#define ANTENNA_DELAY 16384
static uint32_t t=10, status=0, state=0x050500;
static int irq=0;static unsigned resets=0, txstarts=0;
uint32_t millis(){return t;} void delayMicroseconds(unsigned){} int digitalRead(int){return irq;}
void regIO(uint8_t reg,uint16_t sub,uint8_t*b,size_t n,bool write){if(reg==0x36){if(write&&sub==3&&(*b&0x10)==0)resets++;else if(!write)*b=0xf0;return;}uint32_t v=reg==0x0f?status:state;for(size_t i=0;i<n;i++)b[i]=(v>>(8*i))&255;}
struct __attribute__((packed)) Frame {uint16_t magic;uint8_t src,dst;uint32_t seq;};
struct Report{char magic[4];uint32_t seq;uint8_t tx,rx;uint16_t count;float magnitude[128];};
static Frame incoming={0x5543,1,0,42};
static byte rxWire[17]={},txWire[19]={};static bool framed=false;static size_t txLen=0;
struct Mock{int MODE_LONGDATA_FAST_ACCURACY=0,CHANNEL_5=5;void idle(){state=0x010000;}void clearAllStatus(){status=0;}void newReceive(){}void setDefaults(){}void receivePermanently(bool){}void startReceive(){state=0x050500;}void newTransmit(){}void setData(byte* p,size_t n){txLen=n;memcpy(txWire,p,n);}void startTransmit(){txstarts++;}void select(int){}void newConfiguration(){}void setDeviceAddress(int){}void setNetworkId(int){}void enableMode(int){}void setChannel(int){}void setReceiverAutoReenable(bool){}void interruptOnReceiveTimeout(bool){}void setFrameFilter(bool){}void commitConfiguration(){}void setAntennaDelay(int){}size_t getDataLength(){return framed?sizeof(rxWire):sizeof(Frame);}void getData(byte*b,size_t n){if(framed)memcpy(b,rxWire,n);else memcpy(b,&incoming,n);}} DW1000;
static bool lightBoot=false;static unsigned powerCaptured=0;void capturePower(uint8_t,uint32_t,bool){powerCaptured++;}
static bool transmitting=false,pendingReply=false,commandSeen=false,haveCIR=false,batchValid[5]={};static uint32_t txAt=0,lastCommand=0,replySeq=0,replyAt=0,cirAt=0,batchAt[5]={},batchCount[5]={};static uint8_t replyDst=0,SLOT_TX[12]={},SLOT_RX[12]={};static Report latest,batchReports[5];
struct {uint32_t txRequested,txSeq,txDst,txDone,txTimeout,radioErrors,rxFrames,rxOther,rxBadLength,cirGood,cirBad;} dbg={};
bool readCIR(Report& r){r.magnitude[0]=1;return true;}bool debugLine(const char*,...){return true;}
'''
main=r'''
int main(){listen();assert(radioPhase==RADIO_RX);
 sendFrame(1,1);assert(transmitting&&radioPhase==RADIO_TX&&txstarts==1);assert(txLen==17&&txWire[0]==0x41&&txWire[1]==0x88&&txWire[6]==2);status=TX_COMPLETE;serviceRadio();assert(!transmitting&&dbg.txDone==1&&irqMisses==1&&radioPhase==RADIO_RX);
 assert(rxResets==0); // normal TX->RX must not reset the receiver
 status=RX_GOOD;serviceRadio();assert(dbg.rxFrames==0&&rxGoodSince!=0); // wait for LDE
 status=RX_GOOD|RX_LDE_DONE;serviceRadio();assert(dbg.rxFrames==1&&dbg.cirGood==1&&latest.seq==42&&batchValid[1]);
 status=RX_GOOD|RX_LDE_DONE|(1UL<<17);serviceRadio();assert(dbg.cirGood==2&&rxFcsGood==2&&rxResets==0); // good frame before non-corrupt timeout
 status=RX_GOOD|RX_LDE_ERROR;serviceRadio();assert(dbg.rxFrames==3&&dbg.cirBad==1&&rxLdeMiss==1&&lastRxError==(RX_GOOD|RX_LDE_ERROR));
 status=RX_GOOD|(1UL<<15);serviceRadio();assert(dbg.rxFrames==3&&rxErrorBits[1]==1); // corrupt CRC never enters CIR
 status=RX_GOOD;serviceRadio();t+=6;serviceRadio();assert(dbg.rxFrames==4&&dbg.cirBad==2&&rxLdeMiss==2); // bounded LDE wait
 unsigned errorsBefore=dbg.radioErrors;
 sendFrame(2,1);t+=51;serviceRadio();assert(dbg.txTimeout==1&&radioPhase==RADIO_RX&&!transmitting);
 sendFrame(3,1);t+=51;serviceRadio();assert(dbg.txTimeout==2&&radioReinits==1&&radioPhase==RADIO_RX);
 status=1UL<<17;serviceRadio();assert(dbg.radioErrors==errorsBefore+1&&radioPhase==RADIO_RX&&lastRxError==(1UL<<17)&&rxErrorBits[3]==1);
 state=0x010000;t+=50;serviceRadio();t+=160;serviceRadio();assert(rxWatchdog==1&&radioPhase==RADIO_RX);
 unsigned previous=rxWatchdog;t+=200;serviceRadio();assert(rxWatchdog==previous); // a quiet but armed receiver is not a fault
 lightBoot=true;unsigned old=dbg.cirGood;status=RX_GOOD|RX_LDE_DONE;serviceRadio();assert(powerCaptured==5&&dbg.cirGood==old);
 framed=true;encodePassive(incoming,rxWire);status=RX_GOOD|RX_LDE_DONE;serviceRadio();assert(powerCaptured==6);rxWire[6]=99;status=RX_GOOD|RX_LDE_DONE;serviceRadio();assert(powerCaptured==6&&dbg.rxBadLength==1);
 puts("PASS: TX completion without IRQ, no reset on normal TX, bounded LDE wait, good CRC and CIR, bad CRC/LDE rejection, RX error snapshots, timeout/reinit, idle watchdog, quiet RX, four matching sketches");}
'''
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'test.cpp';p.write_text(header+core+service+main)
    exe=Path(d)/'test';subprocess.run(['g++','-std=c++11','-Wall','-Wextra',str(p),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
