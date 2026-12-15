// Passive multistatic UWB: all four nodes stay fixed. No Internet or cloud.
#define NODE_ID 4
#include "Arduino.h"
#include "esp_system.h"
#include "dual_mode.h"
#include "SPI.h"
#include "WiFi.h"
#include "WebServer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#define WIFI_SSID "P412"
#define WIFI_PASSWORD "987654321"
#define WEB_ORIGIN "https://uwb-phi.vercel.app"
#define PIN_RST 25
#define PIN_IRQ 34
#define PIN_SS 27
#define OLED_SDA 21
#define OLED_SCL 22
#define ANTENNA_DELAY 16384
#include <stdint.h>
#include <stdarg.h>
#define DEBUG_SLOT_MS 250
#include <stdio.h>
#include <math.h>
#include <string.h>
#include "Wire.h"
#include <initializer_list>
#include "src/DW1000/DW1000.h"
struct Feedback {
 uint32_t session,seq,receivedMs;
 unsigned mode,frame,status,synthetic,links;
 float x,y,confidence,uncertainty;
};
static inline bool parseFeedback(const char* text, Feedback& out);
static inline bool parseFeedback(const char* text, Feedback& out) {
 Feedback f={}; unsigned version=0; unsigned long session=0,seq=0; int end=0;
 if(sscanf(text,"S,%u,%lu,%lu,%u,%u,%u,%u,%f,%f,%f,%u,%f%n",&version,&session,&seq,&f.mode,&f.frame,&f.status,&f.synthetic,&f.x,&f.y,&f.confidence,&f.links,&f.uncertainty,&end)!=12 || text[end]!='\0') return false;
 if(version!=1 || !session || session>0xffffffffUL || seq>0xffffffffUL || f.mode!=1 || f.frame>1 || f.status>5 || f.synthetic>1 || f.links>6) return false;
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
 if(!oledBegin()){Serial.println("[OLED] Unavailable; radio continues");vTaskDelete(nullptr);return;}
 Serial.printf("[OLED] Ready at 0x%02X\n", (unsigned)oledAddr);
 Feedback f={}; bool have=false; bool blink=false; char line[32];
 for(;;){
  Feedback next; if(xQueueReceive(displayQueue,&next,0)==pdTRUE){f=next;have=true;}
  memset(fb,0,sizeof(fb));
  snprintf(line,sizeof(line),"%s %d %s","NODE",NODE_ID,WiFi.status()==WL_CONNECTED?"WIFI":"OFFLINE");oledText(0,0,line);blink=!blink;if(blink)oledText(0,122,"*");
  if(WiFi.status()!=WL_CONNECTED){oledText(2,0,"CONNECTING WIFI");}
  else if(!(freshFeedback(f,millis(),have))){oledText(2,0,have?"SERVER TIMEOUT":"WAIT SERVER");oledText(4,0,"NO LIVE POSITION");String ip=WiFi.localIP().toString();oledText(6,0,ip.c_str());}
  else {
   snprintf(line,sizeof(line),"%s %s",f.mode==1?"PASSIVE":"ACTIVE",f.frame?"RELATIVE":"ROOM");oledText(1,0,line);
   if(f.synthetic)oledText(2,0,"SYNTHETIC WEIGHTS");else if(f.mode==2)oledText(2,0,"TRAINED RANGE MODEL");else oledText(2,0,"MODEL INFERENCE");
   if(f.status==1 || f.status==2){
    snprintf(line,sizeof(line),"X:%.2f M",f.x);oledText(3,0,line);
    snprintf(line,sizeof(line),"Y:%.2f M",f.y);oledText(4,0,line);
    if(f.confidence>=0)snprintf(line,sizeof(line),"Q:%d%% LINKS:%u/6",(int)roundf(f.confidence*100),f.links);else snprintf(line,sizeof(line),"LINKS:%u/6",f.links);oledText(5,0,line);
    if(f.uncertainty>=0){snprintf(line,sizeof(line),"UNC:%.2f M",f.uncertainty);oledText(6,0,line);}
    oledText(7,0,f.status==2?"DEGRADED":"TRACKING");
   }else {const char* names[]={"WAIT DATA","TRACKING","DEGRADED","CALIBRATING","NO FRESH DATA","SERVER ERROR"};oledText(4,0,names[f.status]);oledText(6,0,"NO LIVE POSITION");}
  }
  oledFlush();vTaskDelay(pdMS_TO_TICKS(250));
 }
}

void regIO(uint8_t reg,uint16_t sub,uint8_t *buf,size_t n,bool write){
 SPI.beginTransaction(SPISettings(2000000,MSBFIRST,SPI_MODE0)); digitalWrite(PIN_SS,LOW);
 SPI.transfer(reg | (write?0x80:0) | (sub?0x40:0));
 if(sub){SPI.transfer((sub&127)|(sub>127?0x80:0)); if(sub>127)SPI.transfer(sub>>7);}
 for(size_t i=0;i<n;i++){uint8_t v=SPI.transfer(write?buf[i]:0); if(!write)buf[i]=v;}
 delayMicroseconds(5); digitalWrite(PIN_SS,HIGH); SPI.endTransaction();
}

WebServer http(80); bool transmitting=false,httpStarted=false;
struct __attribute__((packed)) Frame {uint16_t magic; uint8_t src,dst; uint32_t seq;};
struct __attribute__((packed)) Report {char magic[4]; uint32_t seq; uint8_t tx,rx; uint16_t count; float magnitude[128];};
static_assert(sizeof(Report)==524,"CIR1 layout");
bool readCIR(Report& r);
struct PowerReport {uint32_t seq,at; float rx,fp,quality; bool valid;};
static PowerReport powerReports[5]={};
static void capturePower(uint8_t src,uint32_t seq,bool ldeReady){
 float rx=DW1000.getReceivePower(), fp=ldeReady?DW1000.getFirstPathPower():NAN, q=DW1000.getReceiveQuality();
 powerReports[src]={seq,millis(),rx,fp,q,(isfinite(rx)&&rx>=-150&&rx<=20)||(isfinite(fp)&&fp>=-150&&fp<=20)||(isfinite(q)&&q>0&&q<=100000)};
}
static String powerNumber(float v,bool quality=false){return isfinite(v)&&(quality?(v>0&&v<=100000):(v>=-150&&v<=20))?String(v,3):String("null");}
static uint32_t txAt=0; static Feedback lastFeedback={}; static bool haveFeedback=false;
static Report latest; static bool haveCIR=false; static uint32_t cirAt=0;
// Coordinator owns the radio schedule. Reverse links are diagnostics only.
static const uint8_t SLOT_TX[12]={0,0,0,1,1,2,1,2,4,2,4,4};
static const uint8_t SLOT_RX[12]={1,2,4,2,4,4,0,0,0,1,1,2};
static Report batchReports[5]; static uint32_t batchAt[5]={}, batchCount[5]={};
static bool batchValid[5]={};
static uint32_t scanLease=0, nextSlotAt=0, scanSeq=0, bootId=0;
static bool scanEnabled=false, pendingReply=false;
static uint32_t replyAt=0, replySeq=0, lastCommand=0; static bool commandSeen=false;
static uint8_t replyDst=0;
static const uint32_t SLOT_MS=100, LEASE_MS=5000; // legacy scheduler protocol; browser direct preferred
static bool scanning(uint32_t now){return scanEnabled&&(int32_t)(scanLease-now)>0;}

// Counters are owned by the main task, not by interrupt callbacks or the OLED task.
struct DebugCounters {
 uint32_t txRequested,txDone,txTimeout,rxFrames,rxOther,rxBadLength,radioErrors;
 uint32_t cirGood,cirBad,httpHealth,httpPulse,httpCIR,httpFeedback,httpRejected;
 uint32_t pulseRejected,cirMiss,feedbackRejected,txSeq;
 unsigned txDst,firstPath;
 float cirPeak;
};
static DebugCounters dbg={};
static uint32_t debugAt=0;
static unsigned debugSlot=0;
// A short, nonblocking log: do not wait for the UART while handling UWB.
static bool debugLine(const char* fmt,...){
 char line[120]; va_list args; va_start(args,fmt);
 int n=vsnprintf(line,sizeof(line),fmt,args);va_end(args);
 if(n<0)return true;
 size_t len=(n>=(int)sizeof(line)-1)?sizeof(line)-2:(size_t)n;
 line[len++]='\n';
 if(Serial.availableForWrite()<(int)len)return false;
 Serial.write((const uint8_t*)line,len);return true;
}
static const char* wifiStatusName(int state){
 switch(state){
 case WL_IDLE_STATUS:return "IDLE";case WL_NO_SSID_AVAIL:return "NO_SSID";
 case WL_SCAN_COMPLETED:return "SCAN_DONE";case WL_CONNECTED:return "CONNECTED";
 case WL_CONNECT_FAILED:return "CONNECT_FAILED";case WL_CONNECTION_LOST:return "CONNECTION_LOST";
 case WL_DISCONNECTED:return "DISCONNECTED";default:return "UNKNOWN";
 }
}
static void debugTick(){
 uint32_t now=millis();if(now-debugAt<DEBUG_SLOT_MS)return;debugAt=now;
 bool sent=false;int wifi=(int)WiFi.status();
 switch(debugSlot){
 case 0: {
  String ip=WiFi.localIP().toString();
  sent=debugLine("[WIFI] node=%d state=%s(%d) ip=%s RSSI=%ld dBm http=%s",NODE_ID,wifiStatusName(wifi),wifi,ip.c_str(),wifi==WL_CONNECTED?(long)WiFi.RSSI():0L,httpStarted?"ON":"OFF");break;
 }
 case 1:sent=debugLine("[TX] req=%lu done=%lu timeout=%lu busy=%d last_seq=%lu dst=%u",(unsigned long)dbg.txRequested,(unsigned long)dbg.txDone,(unsigned long)dbg.txTimeout,(int)transmitting,(unsigned long)dbg.txSeq,dbg.txDst);break;
 case 2:sent=debugLine("[RX] frames=%lu other=%lu bad_len=%lu errors=%lu irq=%d",(unsigned long)dbg.rxFrames,(unsigned long)dbg.rxOther,(unsigned long)dbg.rxBadLength,(unsigned long)dbg.radioErrors,digitalRead(PIN_IRQ));break;
 case 3:sent=debugLine("[CIR] ok=%lu fail=%lu last_seq=%lu tx=%u fp=%u peak=%.1f age=%ldms",(unsigned long)dbg.cirGood,(unsigned long)dbg.cirBad,(unsigned long)latest.seq,(unsigned)latest.tx,dbg.firstPath,dbg.cirPeak,haveCIR?(long)(now-cirAt):-1L);break;
 case 4:sent=debugLine("[HTTP] health=%lu pulse=%lu cir=%lu feedback=%lu denied=%lu",(unsigned long)dbg.httpHealth,(unsigned long)dbg.httpPulse,(unsigned long)dbg.httpCIR,(unsigned long)dbg.httpFeedback,(unsigned long)dbg.httpRejected);break;
 case 5:sent=debugLine("[HTTP] invalid_pulse=%lu cir_miss=%lu invalid_feedback=%lu",(unsigned long)dbg.pulseRejected,(unsigned long)dbg.cirMiss,(unsigned long)dbg.feedbackRejected);break;
 case 6:
  if(!haveFeedback)sent=debugLine("[POSITION] waiting for browser feedback; open %s",WEB_ORIGIN);
  else if(!freshFeedback(lastFeedback,now,true))sent=debugLine("[POSITION] stale feedback age=%lums",(unsigned long)(now-lastFeedback.receivedMs));
  else if(lastFeedback.status==1||lastFeedback.status==2)sent=debugLine("[POSITION] x=%.2fm y=%.2fm conf=%.2f links=%u/6 status=%u synthetic=%u",lastFeedback.x,lastFeedback.y,lastFeedback.confidence,lastFeedback.links,lastFeedback.status,lastFeedback.synthetic);
  else sent=debugLine("[POSITION] no live position status=%u links=%u/6 synthetic=%u",lastFeedback.status,lastFeedback.links,lastFeedback.synthetic);
  break;
 case 7:sent=debugLine("[SYSTEM] uptime=%lus heap=%lu B node=%d",(unsigned long)(now/1000),(unsigned long)ESP.getFreeHeap(),NODE_ID);break;
 }
 if(sent)debugSlot=(debugSlot+1)%8;
}
// Passive-only half-duplex control. One task owns SPI; no IRQ callbacks or HTTP
// while a transmission is in flight. SYS_STATUS is polled even if IRQ is low.
enum RadioPhase : uint8_t { RADIO_IDLE, RADIO_RX, RADIO_TX, RADIO_RECOVERY };
static RadioPhase radioPhase=RADIO_IDLE;
static uint32_t radioStatus=0, timeoutStatus=0, timeoutState=0, rxResets=0, radioReinits=0, irqMisses=0, txStreak=0;
static bool manualQueued=false;static uint32_t manualSeq=0;static uint8_t manualDst=0;
static uint32_t lastReinit=0, stateCheckAt=0, stateIdleSince=0, hardwareState=0, rxWatchdog=0;
static constexpr uint32_t TX_COMPLETE=1UL<<7;
static constexpr uint32_t RX_GOOD=1UL<<14;
static constexpr uint32_t RX_LDE_DONE=1UL<<10;
static constexpr uint32_t RX_LDE_ERROR=1UL<<18;
static constexpr uint32_t RX_INVALID_FRAME=(1UL<<12)|(1UL<<15)|(1UL<<16)|(1UL<<20);
static uint32_t lastRxError=0,lastRxErrorState=0,lastRxGood=0,rxErrorCount=0,rxFcsGood=0,rxLdeMiss=0,rxGoodSince=0;
static uint32_t rxErrorBits[8]={};
static constexpr uint8_t RX_ERROR_BITS[8]={12,15,16,17,18,20,21,26};
static void rememberRxError(uint32_t status,uint32_t state){
 lastRxError=status;lastRxErrorState=state;++rxErrorCount;
 for(unsigned i=0;i<8;i++)if(status&(1UL<<RX_ERROR_BITS[i]))++rxErrorBits[i];
}
static constexpr uint32_t RX_ERRORS=(1UL<<12)|(1UL<<15)|(1UL<<16)|(1UL<<17)|(1UL<<18)|(1UL<<20)|(1UL<<21)|(1UL<<26)|(1UL<<29);
static constexpr uint32_t CLOCK_ERRORS=(1UL<<24)|(1UL<<25);
static uint32_t readReg32(uint8_t reg){uint8_t b[4];regIO(reg,0,b,4,false);return uint32_t(b[0])|(uint32_t(b[1])<<8)|(uint32_t(b[2])<<16)|(uint32_t(b[3])<<24);}
static const char* radioPhaseName(){switch(radioPhase){case RADIO_RX:return "RX";case RADIO_TX:return "TX";case RADIO_RECOVERY:return "RECOVERY";default:return "IDLE";}}
static void resetReceiver(){ // DW1000 manual: PMSC_CTRL0 SOFTRESET bit 28 only.
 DW1000.idle();uint8_t v;regIO(0x36,3,&v,1,false);uint8_t reset=v&0xEF;regIO(0x36,3,&reset,1,true);delayMicroseconds(5);v|=0x10;regIO(0x36,3,&v,1,true);++rxResets;
}
static void configureRadio(){
 DW1000.select(PIN_SS);DW1000.newConfiguration();DW1000.setDefaults();DW1000.setDeviceAddress(NODE_ID+1);DW1000.setNetworkId(10);DW1000.enableMode(DW1000.MODE_LONGDATA_FAST_ACCURACY);DW1000.setChannel(DW1000.CHANNEL_5);DW1000.setReceiverAutoReenable(false);DW1000.interruptOnReceiveTimeout(true);DW1000.setFrameFilter(false);DW1000.commitConfiguration();DW1000.setAntennaDelay(ANTENNA_DELAY);
}
static bool known(unsigned id){return id==0||id==1||id==2||id==4;}
static constexpr size_t PASSIVE_MAC_LEN=9;
static void encodePassive(const Frame& f,uint8_t* wire){
 wire[0]=0x41;wire[1]=0x88;wire[2]=(uint8_t)f.seq;wire[3]=0xCA;wire[4]=0xDE;
 wire[5]=0xA5;wire[6]=f.dst+1;wire[7]=0xA5;wire[8]=f.src+1;
 memcpy(wire+PASSIVE_MAC_LEN,&f,sizeof(f));
}
static bool decodePassive(Frame& f){
 size_t n=DW1000.getDataLength();
 if(n==sizeof(f)){DW1000.getData((byte*)&f,sizeof(f));return true;}
 if(n!=PASSIVE_MAC_LEN+sizeof(f))return false;
 uint8_t wire[PASSIVE_MAC_LEN+sizeof(f)];DW1000.getData(wire,sizeof(wire));
 memcpy(&f,wire+PASSIVE_MAC_LEN,sizeof(f));
 return wire[0]==0x41&&wire[1]==0x88&&wire[3]==0xCA&&wire[4]==0xDE&&wire[5]==0xA5&&wire[6]==f.dst+1&&wire[7]==0xA5&&wire[8]==f.src+1;
}
void listen(){DW1000.newReceive();DW1000.setDefaults();DW1000.receivePermanently(false);DW1000.startReceive();radioPhase=RADIO_RX;stateIdleSince=0;rxGoodSince=0;}
void sendFrame(uint32_t seq,uint8_t dst,uint16_t magic=0x5543){
 // Normal turnaround is TRXOFF via newTransmit, not a receiver reset.
 DW1000.idle();DW1000.clearAllStatus();Frame f={magic,NODE_ID,dst,seq};++dbg.txRequested;dbg.txSeq=seq;dbg.txDst=dst;
 DW1000.newTransmit();DW1000.setDefaults();uint8_t wire[PASSIVE_MAC_LEN+sizeof(Frame)+2]={};encodePassive(f,wire);DW1000.setData(wire,PASSIVE_MAC_LEN+sizeof(f));
 radioPhase=RADIO_TX;transmitting=true;txAt=millis();DW1000.startTransmit();
}
static void recoverRadio(bool hard){
 radioPhase=RADIO_RECOVERY;transmitting=false;pendingReply=false;
 resetReceiver();DW1000.clearAllStatus();
 if(hard && (!lastReinit || millis()-lastReinit>=5000)){lastReinit=millis();++radioReinits;configureRadio();txStreak=0;}
 listen();
}
// Read accumulator immediately after reception, before rearming RX.
// RX_TIME FP_INDEX is Q10.6. ACC_MEM starts with a dummy byte, then signed I/Q pairs.
bool readCIR(Report& r){
 uint8_t idx[2];regIO(0x15,5,idx,2,false);uint16_t raw=idx[0]|((uint16_t)idx[1]<<8);unsigned first=raw>>6;float frac=(raw&63)/64.0f;
 if(first==0||first+128>=1016)return false;
 uint8_t old[2],clk[2],buf[1+129*4];regIO(0x36,0,old,2,false);clk[0]=(old[0]&~0x0c)|0x48;clk[1]=old[1]|0x80;regIO(0x36,0,clk,2,true);regIO(0x25,first*4,buf,sizeof(buf),false);regIO(0x36,0,old,2,true);
 float amp[129];for(unsigned k=0;k<129;k++){unsigned o=1+4*k;int16_t re=(int16_t)(buf[o]|((uint16_t)buf[o+1]<<8));int16_t im=(int16_t)(buf[o+2]|((uint16_t)buf[o+3]<<8));amp[k]=hypotf((float)re,(float)im);}
 float peak=0;for(unsigned k=0;k<128;k++){r.magnitude[k]=(1-frac)*amp[k]+frac*amp[k+1];peak=fmaxf(peak,r.magnitude[k]);}if(peak>0){dbg.firstPath=first;dbg.cirPeak=peak;return true;}return false;
}
// Read terminal status once, then process only the currently owned phase.
// A good RX frame is copied before clearing/rearming the receiver.
static void serviceRadio(){
 radioStatus=readReg32(0x0F);
 if(radioPhase==RADIO_TX){
  if(radioStatus&TX_COMPLETE){if(!digitalRead(PIN_IRQ))++irqMisses;++dbg.txDone;transmitting=false;txStreak=0;DW1000.clearAllStatus();listen();}
  else if((radioStatus&CLOCK_ERRORS)||millis()-txAt>=50){timeoutStatus=radioStatus;timeoutState=readReg32(0x19);++dbg.txTimeout;++txStreak;debugLine("[RADIO] TX timeout status=0x%08lX state=0x%08lX",(unsigned long)timeoutStatus,(unsigned long)timeoutState);recoverRadio(txStreak>=2);}
  return;
 }
 if(radioPhase!=RADIO_RX)return;
 // Preserve a CRC-good frame before clearing status. Overrun/header/CRC/decode
 // faults are not valid frames, even if a stale good bit is also set.
 if((radioStatus&(CLOCK_ERRORS|RX_INVALID_FRAME))||(!(radioStatus&RX_GOOD)&&(radioStatus&RX_ERRORS))){
  rememberRxError(radioStatus,readReg32(0x19));++dbg.radioErrors;recoverRadio((radioStatus&CLOCK_ERRORS)!=0);return;
 }
 if(!(radioStatus&RX_GOOD)){
  if(rxGoodSince){if(millis()-rxGoodSince<5)return;rememberRxError(radioStatus,readReg32(0x19));++dbg.radioErrors;recoverRadio(false);return;}
  // A quiet channel is normal: recover only when SYS_STATE actually reports IDLE
  // for >=150 ms despite software RX. Recheck terminal events before resetting.
  uint32_t now=millis();if(now-stateCheckAt>=50){stateCheckAt=now;hardwareState=readReg32(0x19);
   bool idle=((hardwareState>>16)&0xff)==1&&((hardwareState>>8)&0xff)==0;
   if(!idle)stateIdleSince=0;else if(!stateIdleSince)stateIdleSince=now;
   else if(now-stateIdleSince>=150){uint32_t latestStatus=readReg32(0x0F);if(!(latestStatus&(RX_GOOD|RX_ERRORS|CLOCK_ERRORS))){++rxWatchdog;recoverRadio(false);}}
  }return;
 }
 // RXFCG can precede LDE completion: allow a bounded wait before reading CIR.
 if(!(radioStatus&(RX_LDE_DONE|RX_LDE_ERROR))){
  if(!rxGoodSince)rxGoodSince=millis();
  if(millis()-rxGoodSince<5)return;
 }
 lastRxGood=radioStatus;++rxFcsGood;
 const bool ldeReady=(radioStatus&RX_LDE_DONE)&&!(radioStatus&RX_LDE_ERROR);
 if(!ldeReady){++rxLdeMiss;rememberRxError(radioStatus,readReg32(0x19));}
 if(!digitalRead(PIN_IRQ))++irqMisses;
 ++dbg.rxFrames;Frame f;Report r;bool valid=false;
 if(decodePassive(f)){
  if(f.magic==0x5544&&f.src==0&&f.dst==NODE_ID&&NODE_ID!=0&&SLOT_TX[f.seq%12]==NODE_ID){
   if(!commandSeen||f.seq!=lastCommand){commandSeen=true;lastCommand=f.seq;replySeq=f.seq;replyDst=SLOT_RX[f.seq%12];replyAt=millis()+12;pendingReply=true;}
  }else if(f.magic==0x5543&&f.dst==NODE_ID&&known(f.src)&&f.src!=NODE_ID){
   capturePower(f.src,f.seq,ldeReady);if(!lightBoot){memcpy(r.magic,"CIR1",4);r.seq=f.seq;r.tx=f.src;r.rx=NODE_ID;r.count=128;valid=ldeReady&&readCIR(r);if(valid)++dbg.cirGood;else ++dbg.cirBad;}
  }else ++dbg.rxOther;
 }else ++dbg.rxBadLength;
 if(valid){latest=r;haveCIR=true;cirAt=millis();batchReports[r.tx]=r;batchAt[r.tx]=cirAt;batchValid[r.tx]=true;++batchCount[r.tx];}
 if(!ldeReady){++dbg.radioErrors;recoverRadio(false);}else{DW1000.clearAllStatus();listen();}
}
// Browser-origin restrictions are not authentication. Trusted LAN only.
void cors(){http.sendHeader("Access-Control-Allow-Origin",http.header("Origin"));http.sendHeader("Vary","Origin");http.sendHeader("Access-Control-Allow-Methods","GET, POST, OPTIONS");http.sendHeader("Access-Control-Allow-Headers","Content-Type, X-UWB-Request");http.sendHeader("Access-Control-Allow-Private-Network","true");http.sendHeader("Access-Control-Max-Age","600");http.sendHeader("Cache-Control","no-store");}
bool authorized(){
 String origin=http.header("Origin");
 // Direct navigation to /health is read-only and useful for finding a board.
 if(origin.length()==0 && http.method()==HTTP_GET && http.uri()=="/health"){http.sendHeader("Cache-Control","no-store");return true;}
 if(origin!=WEB_ORIGIN && origin!="http://localhost:8000" && origin!="http://127.0.0.1:8000"){++dbg.httpRejected;http.send(403,"text/plain","Origin rejected");return false;}
 cors();
 if(http.method()==HTTP_OPTIONS){http.send(204);return false;}
 // Non-secret header forces CORS preflight for writes; no device token needed.
 if(http.method()==HTTP_POST && http.header("X-UWB-Request")!="1"){++dbg.httpRejected;http.send(403,"text/plain","Missing UWB request header");return false;}
 return true;
}
void configureHTTP(){const char* headers[]={"Origin","X-UWB-Request","Access-Control-Request-Private-Network"};http.collectHeaders(headers,3);
 registerModeEndpoint(http,lightBoot?"light":"passive",NODE_ID);
 http.on("/power",HTTP_ANY,[]{if(!authorized())return;if(http.method()!=HTTP_GET){http.send(405);return;}String tx=http.arg("tx");if(tx!="0"&&tx!="1"&&tx!="2"&&tx!="4"){http.send(400);return;}uint8_t src=tx.toInt();const auto& r=powerReports[src];if(!r.valid||millis()-r.at>1500||http.arg("seq")!=String(r.seq)){http.send(404);return;}String out=String("{\"id\":")+NODE_ID+",\"tx\":"+src+",\"boot\":"+bootId+",\"seq\":"+r.seq+",\"age_ms\":"+(millis()-r.at)+",\"rx_dbm\":"+powerNumber(r.rx)+",\"fp_dbm\":"+powerNumber(r.fp)+",\"quality\":"+powerNumber(r.quality,true)+"}";http.send(200,"application/json",out);});
 http.on("/scan",HTTP_ANY,[]{if(!authorized())return;if(http.method()!=HTTP_POST){http.send(405);return;}if(NODE_ID!=0){http.send(400,"text/plain","Coordinator is Node 0");return;}if(http.arg("run")!="1"&&http.arg("run")!="0"){http.send(400);return;}uint32_t now=millis();if(http.arg("run")=="1"){if(manualQueued||transmitting){http.send(409,"text/plain","Radio busy");return;}if(!scanning(now))nextSlotAt=now;scanEnabled=true;scanLease=now+LEASE_MS;}else scanEnabled=false;http.send(200,"application/json","{\"ok\":true}");});
 http.on("/batch",HTTP_ANY,[]{if(!authorized())return;if(http.method()!=HTTP_GET){http.send(405);return;}String out="{\"id\":"+String(NODE_ID)+",\"boot\":"+String(bootId)+",\"scan_seq\":"+String(scanSeq)+",\"scanning\":"+(scanning(millis())?"true":"false")+",\"tx_done\":"+String(dbg.txDone)+",\"tx_timeout\":"+String(dbg.txTimeout)+",\"rx_frames\":"+String(dbg.rxFrames)+",\"cir_fail\":"+String(dbg.cirBad)+",\"radio_phase\":\""+radioPhaseName()+"\",\"sys_status\":"+String(radioStatus)+",\"timeout_status\":"+String(timeoutStatus)+",\"timeout_state\":"+String(timeoutState)+",\"sys_state\":"+String(hardwareState)+",\"rx_watchdog\":"+String(rxWatchdog)+",\"rx_resets\":"+String(rxResets)+",\"radio_reinits\":"+String(radioReinits)+",\"irq_misses\":"+String(irqMisses)+",\"rx_errors\":"+String(rxErrorCount)+",\"rx_fcs_good\":"+String(rxFcsGood)+",\"rx_lde_miss\":"+String(rxLdeMiss)+",\"last_rx_error_status\":"+String(lastRxError)+",\"last_rx_error_state\":"+String(lastRxErrorState)+",\"last_rx_good_status\":"+String(lastRxGood)+",\"rx_error_bits\":[";for(unsigned k=0;k<8;k++){if(k)out+=',';out+=String(rxErrorBits[k]);}out+="],\"reports\":[";out.reserve(6800);bool comma=false;for(int src=0;src<5;src++){if(!batchValid[src]||millis()-batchAt[src]>3000)continue;if(comma)out+=',';comma=true;out+="{\"tx\":"+String(src)+",\"seq\":"+String(batchReports[src].seq)+",\"count\":"+String(batchCount[src])+",\"age_ms\":"+String(millis()-batchAt[src])+",\"samples\":[";for(int k=0;k<128;k++){if(k)out+=',';out+=String(batchReports[src].magnitude[k],5);}out+="]}";}out+="]}";http.send(200,"application/json",out);});

 http.on("/health",HTTP_ANY,[]{if(!authorized())return;++dbg.httpHealth;if(http.method()!=HTTP_GET){http.send(405);return;}http.send(200,"application/json",String("{\"mode\":\"")+(lightBoot?"light":"passive")+"\",\"id\":"+NODE_ID+",\"tag_id\":"+selectedTag+",\"role\":\"fixed\",\"radio_rev\":\"five-mode-v5\"}");});
 http.on("/pulse",HTTP_ANY,[]{if(!authorized())return;++dbg.httpPulse;if(http.method()!=HTTP_POST){http.send(405);return;}unsigned long seq;unsigned dst;int end=0;String cmd=http.arg("cmd");if(scanning(millis())||pendingReply||manualQueued||transmitting||sscanf(cmd.c_str(),"%lu,%u%n",&seq,&dst,&end)!=2||cmd.length()!=end||!known(dst)||dst==NODE_ID){++dbg.pulseRejected;http.send(400,"text/plain","Invalid pulse");return;}manualSeq=(uint32_t)seq;manualDst=(uint8_t)dst;manualQueued=true;http.send(200,"application/json","{\"ok\":true}");});
 http.on("/cir",HTTP_ANY,[]{if(!authorized())return;++dbg.httpCIR;if(http.method()!=HTTP_GET){http.send(405);return;}String src=http.arg("tx");if(src!="0"&&src!="1"&&src!="2"&&src!="4"){http.send(400);return;}const uint8_t sid=src.toInt();const Report& matched=batchReports[sid];if(!batchValid[sid]||millis()-batchAt[sid]>3000||http.arg("seq")!=String(matched.seq)){++dbg.cirMiss;http.send(404,"text/plain","No fresh matching CIR");return;}String out="{\"samples\":[";out.reserve(2200);for(int k=0;k<128;k++){if(k)out+=',';out+=String(matched.magnitude[k],5);}out+="]}";http.send(200,"application/json",out);});
 http.on("/feedback",HTTP_ANY,[]{if(!authorized())return;++dbg.httpFeedback;if(http.method()!=HTTP_POST){http.send(405);return;}Feedback f;String cmd=http.arg("cmd");if(!parseFeedback(cmd.c_str(),f)||!newerFeedback(f,lastFeedback,haveFeedback)){++dbg.feedbackRejected;http.send(400);return;}f.receivedMs=millis();lastFeedback=f;haveFeedback=true;if(displayQueue)xQueueOverwrite(displayQueue,&f);http.send(200,"application/json","{\"ok\":true}");});}
void setup(){
 if (readActiveMode()) { activeSetup(); return; }
 Serial.begin(115200);
 bootId=esp_random(); scanSeq=(esp_random()%100000000)*12U;
 Serial.printf("\n[BOOT] UWB passive node=%d role=%s baud=115200\n",NODE_ID,"FIXED");
 Serial.printf("[BOOT] SPI default pins; DW1000 RST=%d IRQ=%d CS=%d OLED SDA=%d SCL=%d\n",PIN_RST,PIN_IRQ,PIN_SS,OLED_SDA,OLED_SCL);
 Serial.println("[DW1000] Initializing SPI and channel 5...");SPI.begin();DW1000.begin(PIN_IRQ,PIN_RST,false);configureRadio();
 char chip[80];DW1000.getPrintableDeviceIdentifier(chip);Serial.print("[DW1000] ");Serial.println(chip);
 uint8_t devId[4];regIO(0x00,0,devId,sizeof(devId),false);
 uint32_t id=(uint32_t)devId[0]|((uint32_t)devId[1]<<8)|((uint32_t)devId[2]<<16)|((uint32_t)devId[3]<<24);
 Serial.printf("[DW1000] DEV_ID=0x%08lX %s\n",(unsigned long)id,id==0xDECA0130UL?"OK":"UNEXPECTED: check power/SPI/pins");
 DW1000.clearAllStatus();listen();Serial.println("[DW1000] RX armed; half-duplex-v2; waiting for coordinator scan lease");
 WiFi.mode(WIFI_STA);WiFi.setAutoReconnect(true);WiFi.setSleep(false);Serial.printf("[WIFI] Connecting to SSID=%s\n",WIFI_SSID);WiFi.begin(WIFI_SSID,WIFI_PASSWORD);configureHTTP();
 displayQueue=xQueueCreate(1,sizeof(Feedback));if(displayQueue&&xTaskCreatePinnedToCore(oledTask,"oled",4096,nullptr,1,nullptr,0)!=pdPASS){vQueueDelete(displayQueue);displayQueue=nullptr;}
 if(!displayQueue)Serial.println("[OLED] Task or queue allocation failed");
 Serial.printf("[BOOT] Dashboard: %s\n",WEB_ORIGIN);
}
void loop(){
 if (activeBoot) { activeLoop(); return; }
 if (serviceModeRestart()) return;
 serviceRadio();
 // Do not start HTTP/Serial work while waiting for TXFRS.
 if(transmitting||rxGoodSince){delay(1);return;}
 if(WiFi.status()==WL_CONNECTED){if(!httpStarted){http.begin();httpStarted=true;String ip=WiFi.localIP().toString();debugLine("[WIFI] Connected node=%d IP=%s; HTTP port 80",NODE_ID,ip.c_str());}http.handleClient();}else if(httpStarted){http.stop();httpStarted=false;debugLine("[WIFI] Disconnected; HTTP stopped; auto reconnect enabled");}
 serviceRadio();
 if(transmitting||rxGoodSince){delay(1);return;}
 if(manualQueued&&!transmitting){manualQueued=false;sendFrame(manualSeq,manualDst);return;}
 // A missed command or failed transmission is retried at the next scheduled slot.
 uint32_t now=millis();
 if(pendingReply&&(int32_t)(now-replyAt)>=0){pendingReply=false;if(!transmitting&&now-replyAt<25){sendFrame(replySeq,replyDst);return;}}
 if(NODE_ID==0&&scanning(now)&&!manualQueued&&!transmitting&&(int32_t)(now-nextSlotAt)>=0){
   nextSlotAt=now+SLOT_MS;uint32_t q=scanSeq++;unsigned slot=q%12;
   if(SLOT_TX[slot]==0)sendFrame(q,SLOT_RX[slot]);else sendFrame(q,SLOT_TX[slot],0x5544);
 }
 if(!transmitting)debugTick();
 delay(1);
}
