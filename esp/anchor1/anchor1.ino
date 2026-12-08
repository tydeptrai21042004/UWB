// Upload this sketch only to anchor1; edit Wi-Fi and antenna delay below.
#define NODE_ID 1
/* Three anchors (0,1,2), one mobile tag (4). Host schedules DS-TWR.
 * Compact RNG1 UDP report: 14 bytes. Active tracking uses direct range only. */
#include <Arduino.h>
#include <SPI.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <DW1000.h>
#include <math.h>
// Anchors: NODE_ID 0,1,2. Carried mobile TAG: NODE_ID 4.
#define WIFI_SSID "YOUR_WIFI"
#define WIFI_PASSWORD "YOUR_PASSWORD"
#define SERVER_IP "192.168.1.100"
#define SERVER_PORT 9000
#define NODE_PORT 9001
#define PIN_RST 25
#define PIN_IRQ 34
#define PIN_SS 27
#define ANTENNA_DELAY 16384 // replace with calibrated per-board value

#define OLED_SDA 21
#define OLED_SCL 22

#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/queue.h>
// Host-testable ASCII protocol. Status: 0 wait, 1 track, 2 degraded,
// 3 calibrate, 4 no data, 5 error. Mode 1 passive, 2 active.
#include <stdint.h>
#include <stdio.h>
#include <math.h>
#include <string.h>
struct Feedback {
 uint32_t session,seq,receivedMs;
 unsigned mode,frame,status,synthetic,links;
 float x,y,confidence,uncertainty;
};
static inline bool parseFeedback(const char* text, Feedback& out);
static inline bool parseFeedback(const char* text, Feedback& out) {
 Feedback f={}; unsigned version=0; unsigned long session=0,seq=0; int end=0;
 if(sscanf(text,"S,%u,%lu,%lu,%u,%u,%u,%u,%f,%f,%f,%u,%f%n",&version,&session,&seq,&f.mode,&f.frame,&f.status,&f.synthetic,&f.x,&f.y,&f.confidence,&f.links,&f.uncertainty,&end)!=12 || text[end]!='\0') return false;
 if(version!=1 || !session || session>0xffffffffUL || seq>0xffffffffUL || f.mode!=2 || f.frame>1 || f.status>5 || f.synthetic>1 || f.links>3) return false;
 if(!isfinite(f.x)||!isfinite(f.y)||!isfinite(f.confidence)||!isfinite(f.uncertainty)||fabsf(f.x)>10000||fabsf(f.y)>10000||f.confidence < -1||f.confidence>1||f.uncertainty < -1||f.uncertainty>10000) return false;
 f.session=(uint32_t)session; f.seq=(uint32_t)seq; out=f; return true;
}
static inline bool newerFeedback(const Feedback& incoming,const Feedback& previous,bool have);
static inline bool newerFeedback(const Feedback& incoming,const Feedback& previous,bool have) {
 return !have || incoming.session!=previous.session || (int32_t)(incoming.seq-previous.seq)>0;
}
static inline bool freshFeedback(const Feedback& f,uint32_t now,bool have);
static inline bool freshFeedback(const Feedback& f,uint32_t now,bool have) {
 return have && (uint32_t)(now-f.receivedMs)<2500;
}

#include <Wire.h>
#include <initializer_list>
// ---------- OLED ----------
#define OLED_W 128
#define OLED_PAGES 8
static uint8_t oledAddr = 0;
static uint8_t fb[OLED_W * OLED_PAGES];

struct Glyph { char ch; uint8_t col[5]; };
static const Glyph FONT[] = {
 {' ',{0,0,0,0,0}}, {'A',{0x7E,0x11,0x11,0x11,0x7E}},
 {'B',{0x7F,0x49,0x49,0x49,0x36}}, {'C',{0x3E,0x41,0x41,0x41,0x22}},
 {'D',{0x7F,0x41,0x41,0x22,0x1C}}, {'E',{0x7F,0x49,0x49,0x49,0x41}},
 {'F',{0x7F,0x09,0x09,0x09,0x01}}, {'G',{0x3E,0x41,0x49,0x49,0x7A}},
 {'H',{0x7F,0x08,0x08,0x08,0x7F}}, {'I',{0x00,0x41,0x7F,0x41,0x00}},
 {'J',{0x20,0x40,0x41,0x3F,0x01}}, {'K',{0x7F,0x08,0x14,0x22,0x41}},
 {'L',{0x7F,0x40,0x40,0x40,0x40}}, {'M',{0x7F,0x02,0x0C,0x02,0x7F}},
 {'N',{0x7F,0x04,0x08,0x10,0x7F}}, {'O',{0x3E,0x41,0x41,0x41,0x3E}},
 {'P',{0x7F,0x09,0x09,0x09,0x06}}, {'Q',{0x3E,0x41,0x51,0x21,0x5E}},
 {'R',{0x7F,0x09,0x19,0x29,0x46}}, {'S',{0x46,0x49,0x49,0x49,0x31}},
 {'T',{0x01,0x01,0x7F,0x01,0x01}}, {'U',{0x3F,0x40,0x40,0x40,0x3F}},
 {'V',{0x1F,0x20,0x40,0x20,0x1F}}, {'W',{0x3F,0x40,0x38,0x40,0x3F}},
 {'X',{0x63,0x14,0x08,0x14,0x63}}, {'Y',{0x03,0x04,0x78,0x04,0x03}},
 {'Z',{0x61,0x51,0x49,0x45,0x43}},
 {'0',{0x3E,0x45,0x49,0x51,0x3E}}, {'1',{0x00,0x21,0x7F,0x40,0x00}},
 {'2',{0x62,0x51,0x49,0x49,0x46}}, {'3',{0x22,0x41,0x49,0x49,0x36}},
 {'4',{0x18,0x14,0x12,0x7F,0x10}}, {'5',{0x2F,0x49,0x49,0x49,0x31}},
 {'6',{0x3E,0x49,0x49,0x49,0x32}}, {'7',{0x01,0x71,0x09,0x05,0x03}},
 {'8',{0x36,0x49,0x49,0x49,0x36}}, {'9',{0x26,0x49,0x49,0x49,0x3E}},
 {'%',{0x63,0x13,0x08,0x64,0x63}}, {'/',{0x40,0x30,0x08,0x06,0x01}}, {':',{0x00,0x36,0x36,0x00,0x00}}, {'-',{0x08,0x08,0x08,0x08,0x08}},
 {'.',{0x00,0x60,0x60,0x00,0x00}}, {'*',{0x14,0x08,0x3E,0x08,0x14}},
};

static bool oledCmd(uint8_t c) {
  if (!oledAddr) return false;
  Wire.beginTransmission(oledAddr);
  Wire.write((uint8_t)0x00);
  Wire.write(c);
  return Wire.endTransmission() == 0;
}

static bool oledBegin() {
  Wire.begin(OLED_SDA, OLED_SCL, 400000);
  Wire.setTimeOut(8);
  for (uint8_t a : {0x3C, 0x3D}) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) { oledAddr = a; break; }
  }
  if (!oledAddr) return false;
  static const uint8_t INIT[] = {
    0xAE,0xD5,0x80,0xA8,0x3F,0xD3,0x00,0x40,0x8D,0x14,0x20,0x02,
    0xA1,0xC8,0xDA,0x12,0x81,0x7F,0xD9,0xF1,0xDB,0x40,0xA4,0xA6,0x2E,0xAF
  };
  for (uint8_t b : INIT) if (!oledCmd(b)) return false;
  return true;
}

static const uint8_t* glyphOf(char ch) {
  if (ch >= 'a' && ch <= 'z') ch -= 32;
  for (const Glyph& g : FONT) if (g.ch == ch) return g.col;
  return FONT[0].col;
}

static void oledText(uint8_t page, uint8_t x0, const char* s) {
  if (page >= OLED_PAGES) return;
  for (uint8_t x = x0; *s && x <= OLED_W - 6; ++s, x += 6) {
    const uint8_t* g = glyphOf(*s);
    for (uint8_t c = 0; c < 5; ++c) fb[page * OLED_W + x + c] = g[c];
    fb[page * OLED_W + x + 5] = 0;
  }
}

// draw text at double size
static void oledBig(uint8_t page, uint8_t x0, const char* s) {
  if (page + 1 >= OLED_PAGES) return;
  for (uint8_t x = x0; *s && x + 11 < OLED_W; ++s, x += 12) {
    const uint8_t* g = glyphOf(*s);
    for (uint8_t c = 0; c < 5; ++c) {
      uint16_t wide = 0;
      for (uint8_t b = 0; b < 8; ++b) if (g[c] & (1 << b)) wide |= (uint16_t)3 << (b * 2);
      for (uint8_t d = 0; d < 2; ++d) {
        fb[page * OLED_W + x + c * 2 + d] = (uint8_t)wide;
        fb[(page + 1) * OLED_W + x + c * 2 + d] = (uint8_t)(wide >> 8);
      }
    }
  }
}

static void oledFlush() {
  if (!oledAddr) return;
  for (uint8_t p = 0; p < OLED_PAGES; ++p) {
    if (!oledCmd(0xB0 | p) || !oledCmd(0x00) || !oledCmd(0x10)) return;
    for (uint8_t col = 0; col < OLED_W; col += 16) {
      Wire.beginTransmission(oledAddr);
      Wire.write((uint8_t)0x40);
      for (uint8_t i = 0; i < 16; ++i) Wire.write(fb[p * OLED_W + col + i]);
      if (Wire.endTransmission() != 0) return;
    }
  }
}

static uint8_t centerBig(const char* s) {
  const uint16_t w = (uint16_t)strlen(s) * 12;
  return (w >= OLED_W) ? 0 : (uint8_t)((OLED_W - w) / 2);
}


// Only the display task owns Wire and the framebuffer. No OLED I/O in radio callbacks.
static QueueHandle_t displayQueue=nullptr;
static void oledTask(void*) {
 if(!oledBegin()){Serial.println("OLED unavailable; ranging continues");vTaskDelete(nullptr);return;}
 Feedback f={}; bool have=false; char line[32];
 for(;;){
  Feedback next; if(xQueueReceive(displayQueue,&next,0)==pdTRUE){f=next;have=true;}
  memset(fb,0,sizeof(fb));
  snprintf(line,sizeof(line),"%s %d %s",NODE_ID==4?"TAG":"ANCHOR",NODE_ID,WiFi.status()==WL_CONNECTED?"WIFI":"OFFLINE");oledText(0,0,line);
  if(WiFi.status()!=WL_CONNECTED){oledText(2,0,"CONNECTING WIFI");}
  else if(!freshFeedback(f,millis(),have)){oledText(2,0,have?"SERVER TIMEOUT":"WAIT SERVER");oledText(4,0,"NO LIVE POSITION");}
  else {
   snprintf(line,sizeof(line),"%s %s",f.mode==1?"PASSIVE":"ACTIVE",f.frame?"RELATIVE":"ROOM");oledText(1,0,line);
   if(f.synthetic)oledText(2,0,"SYNTHETIC WEIGHTS");else if(f.mode==2)oledText(2,0,"TRAINED RANGE MODEL");else oledText(2,0,"MODEL INFERENCE");
   if(f.status==1 || f.status==2){
    snprintf(line,sizeof(line),"X:%.2f M",f.x);oledText(3,0,line);
    snprintf(line,sizeof(line),"Y:%.2f M",f.y);oledText(4,0,line);
    if(f.confidence>=0)snprintf(line,sizeof(line),"Q:%d%% LINKS:%u/3",(int)roundf(f.confidence*100),f.links);else snprintf(line,sizeof(line),"LINKS:%u/3",f.links);oledText(5,0,line);
    if(f.uncertainty>=0){snprintf(line,sizeof(line),"UNC:%.2f M",f.uncertainty);oledText(6,0,line);}
    oledText(7,0,f.status==2?"DEGRADED":"TRACKING");
   }else {const char* names[]={"WAIT DATA","TRACKING","DEGRADED","CALIBRATING","NO FRESH DATA","SERVER ERROR"};oledText(4,0,names[f.status]);oledText(6,0,"NO LIVE POSITION");}
  }
  oledFlush();vTaskDelay(pdMS_TO_TICKS(250));
 }
}

static Feedback lastFeedback={}; static bool haveFeedback=false;
static_assert(NODE_ID==0 || NODE_ID==1 || NODE_ID==2 || NODE_ID==4,"Invalid NODE_ID");
WiFiUDP udp; IPAddress serverIP;
volatile bool gotRx=false,gotTx=false,gotErr=false;
void rxISR(){gotRx=true;} void txISR(){gotTx=true;} void errISR(){gotErr=true;}
// DW1000 SPI register header and subaddress (UM, ACC_MEM 0x25).
void regIO(uint8_t reg,uint16_t sub,uint8_t *buf,size_t n,bool write){
 SPI.beginTransaction(SPISettings(2000000,MSBFIRST,SPI_MODE0)); digitalWrite(PIN_SS,LOW);
 SPI.transfer(reg | (write?0x80:0) | (sub?0x40:0));
 if(sub){SPI.transfer((sub&127)|(sub>127?0x80:0)); if(sub>127)SPI.transfer(sub>>7);}
 for(size_t i=0;i<n;i++){uint8_t v=SPI.transfer(write?buf[i]:0); if(!write)buf[i]=v;}
 digitalWrite(PIN_SS,HIGH); SPI.endTransaction();
}
uint64_t stamp(uint8_t reg){uint8_t b[5];regIO(reg,0,b,5,false);uint64_t x=0;for(int i=4;i>=0;i--)x=(x<<8)|b[i];return x;}
uint64_t delta(uint64_t a,uint64_t b){return (a-b)&0xffffffffffULL;}
// Asymmetric double-sided two-way ranging; timestamps are 40-bit DW1000 ticks.
double rangeFromTimestamps(uint64_t pTx,uint64_t rRx,uint64_t fTx,uint64_t pRx,uint64_t rTx,uint64_t fRx){
 double Ra=delta(rRx,pTx),Rb=delta(fRx,rTx),Da=delta(fTx,rRx),Db=delta(rTx,pRx);double den=Ra+Rb+Da+Db;
 return den>0?(Ra*Rb-Da*Db)/den*(299702547.0/(499.2e6*128.0)):NAN;
}
struct __attribute__((packed)) Frame {uint16_t magic;uint8_t type,src,dst;uint32_t seq;uint64_t t1,t2,t3;};
struct __attribute__((packed)) Report {char magic[4];uint32_t seq;uint8_t tx,rx;float range;};
static_assert(sizeof(Report)==14,"UDP layout mismatch");
Report report; bool haveRange=false; uint32_t activeSeq=0,sessionAt=0,helloAt=0; uint8_t peer=255,phase=0,txType=0;uint64_t pTx,rRx,fTx,pRx,rTx,fRx;
// phases: 1 initiator awaiting response, 2 responder awaiting final,
// 3 responder awaiting stamp packet, 4 initiator sending final/stamps.
void listen(){DW1000.newReceive();DW1000.setDefaults();DW1000.receivePermanently(false);DW1000.startReceive();}
void sendFrame(uint8_t type,uint8_t dst,uint32_t seq,uint64_t a=0,uint64_t b=0,uint64_t c=0);
void sendFrame(uint8_t type,uint8_t dst,uint32_t seq,uint64_t a,uint64_t b,uint64_t c){
 Frame f={0x5542,type,NODE_ID,dst,seq,a,b,c};txType=type;gotTx=false;DW1000.newTransmit();DW1000.setDefaults();DW1000.setData((byte*)&f,sizeof(f));DW1000.startTransmit();
}
void sendReport(){if(haveRange && isfinite(report.range) && WiFi.status()==WL_CONNECTED){udp.beginPacket(serverIP,SERVER_PORT);udp.write((uint8_t*)&report,sizeof(report));udp.endPacket();}haveRange=false;}
void resetSession(){phase=0;peer=255;haveRange=false;txType=0;gotRx=gotTx=gotErr=false;listen();}
void setup(){
 Serial.begin(115200);SPI.begin();DW1000.begin(PIN_IRQ,PIN_RST);DW1000.select(PIN_SS);DW1000.newConfiguration();DW1000.setDefaults();DW1000.setDeviceAddress(NODE_ID+1);DW1000.setNetworkId(10);DW1000.enableMode(DW1000.MODE_LONGDATA_FAST_ACCURACY);DW1000.setFrameFilter(false);DW1000.commitConfiguration();DW1000.setAntennaDelay(ANTENNA_DELAY);
 DW1000.attachReceivedHandler(rxISR);DW1000.attachSentHandler(txISR);DW1000.attachReceiveFailedHandler(errISR);DW1000.attachReceiveTimeoutHandler(errISR);DW1000.attachErrorHandler(errISR);listen();
 WiFi.mode(WIFI_STA);WiFi.setAutoReconnect(true);WiFi.setSleep(false);WiFi.begin(WIFI_SSID,WIFI_PASSWORD);serverIP.fromString(SERVER_IP);udp.begin(NODE_PORT);Serial.printf("%s %d\n",NODE_ID==4?"TAG":"ANCHOR",NODE_ID);
 displayQueue=xQueueCreate(1,sizeof(Feedback)); if(displayQueue && xTaskCreatePinnedToCore(oledTask,"oled",4096,nullptr,1,nullptr,0)!=pdPASS){vQueueDelete(displayQueue);displayQueue=nullptr;}
}
void loop(){
 if(gotTx){gotTx=false;uint64_t t=stamp(0x17);uint8_t type=txType;txType=0;listen();
  if(type==1)pTx=t;else if(type==2)rTx=t;else if(type==3){fTx=t;delay(3);sendFrame(4,peer,activeSeq,pTx,rRx,fTx);}else if(type==4){phase=0;peer=255;}
 }
 if(gotRx){gotRx=false;Frame f;uint64_t t=stamp(0x15);if(DW1000.getDataLength()!=sizeof(f)){listen();}else{
  DW1000.getData((byte*)&f,sizeof(f));
  if(f.magic!=0x5542||f.dst!=NODE_ID||f.src==NODE_ID||(f.src!=0&&f.src!=1&&f.src!=2&&f.src!=4)){listen();}
  else if(f.type==1 && phase==0){activeSeq=f.seq;peer=f.src;sessionAt=millis();pRx=t;memset(&report,0,sizeof(report));memcpy(report.magic,"RNG1",4);report.seq=f.seq;report.tx=f.src;report.rx=NODE_ID;report.range=NAN;haveRange=true;phase=2;delay(3);sendFrame(2,peer,activeSeq);}
  else if(f.seq==activeSeq && f.src==peer && f.type==2 && phase==1){rRx=t;phase=4;delay(3);sendFrame(3,peer,activeSeq);}
  else if(f.seq==activeSeq && f.src==peer && f.type==3 && phase==2){fRx=t;phase=3;listen();}
  else if(f.seq==activeSeq && f.src==peer && f.type==4 && phase==3){
   double m=rangeFromTimestamps(f.t1,f.t2,f.t3,pRx,rTx,fRx);
   if(isfinite(m)&&m>0&&m<100)report.range=m;listen();sendReport();phase=0;peer=255;
  }else listen();
 }}
 if(gotErr){gotErr=false;if(!txType)listen();}
 if(phase && millis()-sessionAt>45)resetSession();
 if(WiFi.status()==WL_CONNECTED){
  if(millis()-helloAt>=1000){helloAt=millis();udp.beginPacket(serverIP,SERVER_PORT);if(freshFeedback(lastFeedback,millis(),haveFeedback))udp.printf("HELLO,%d,%lu,%lu",NODE_ID,(unsigned long)lastFeedback.session,(unsigned long)lastFeedback.seq);else udp.printf("HELLO,%d",NODE_ID);udp.endPacket();}
  int len=udp.parsePacket();if(len>0){
   IPAddress sender=udp.remoteIP(); uint16_t port=udp.remotePort();char cmd[192];
   int n=udp.read(cmd,sizeof(cmd)-1);while(udp.available())udp.read();
   if(n==len && n>0 && sender==serverIP && port==SERVER_PORT){
    cmd[n]=0; unsigned long seq;unsigned dst;int end=0;Feedback f;
    if(cmd[0]=='S' && parseFeedback(cmd,f) && newerFeedback(f,lastFeedback,haveFeedback) && (!haveFeedback || f.session==lastFeedback.session || !freshFeedback(lastFeedback,millis(),true))){
     f.receivedMs=millis();lastFeedback=f;haveFeedback=true;if(displayQueue)xQueueOverwrite(displayQueue,&f);
    }else if(phase==0 && sscanf(cmd,"P,%lu,%u%n",&seq,&dst,&end)==2 && cmd[end]==0 && (dst==0||dst==1||dst==2||dst==4) && dst!=NODE_ID){
     activeSeq=seq;peer=dst;sessionAt=millis();phase=1;sendFrame(1,peer,activeSeq);
    }
   }
  }
 }
 delay(1);
}
