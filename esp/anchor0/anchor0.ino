// Upload this sketch only to anchor0; edit Wi-Fi, cloud URL, device token and antenna delay.
#define NODE_ID 0
/* Three anchors (0,1,2), one mobile tag (4). Cloud mode: tag schedules DS-TWR over UWB; all boards use HTTPS independently.
 * Compact RNG1 UDP report: 14 bytes. Active tracking uses direct range only. */
#include <Arduino.h>
#include <SPI.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <sys/time.h>
#include <esp_system.h>
#include <DW1000.h>
#include <math.h>
// Anchors: NODE_ID 0,1,2. Carried mobile TAG: NODE_ID 4.
#define WIFI_SSID "YOUR_WIFI"
#define WIFI_PASSWORD "YOUR_PASSWORD"
// Default cloud mode: no PC/gateway, no shared Wi-Fi required. Set 0 for legacy UDP.
#define CLOUD_MODE 1
#define CLOUD_URL "https://YOUR-PROJECT.vercel.app"
#define DEVICE_TOKEN "REPLACE_WITH_THIS_BOARD_TOKEN"
#define CLOUD_INTERVAL_MS 10000UL
#define RADIO_SLOT_MS 150UL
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
  else if(!(CLOUD_MODE ? (have && (uint32_t)(millis()-f.receivedMs)<15000UL) : freshFeedback(f,millis(),have))){oledText(2,0,have?"SERVER TIMEOUT":"WAIT SERVER");oledText(4,0,"NO LIVE POSITION");}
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
Report report; bool haveRange=false;
// Ring buffer owned by radio loop; network task takes a short locked snapshot.
struct CloudSample {uint32_t seq;double t;float d;};
static constexpr unsigned SAMPLE_CAP=64;
static CloudSample sampleRing[SAMPLE_CAP];static unsigned sampleHead=0,sampleCount=0;
static portMUX_TYPE sampleMux=portMUX_INITIALIZER_UNLOCKED;
static double epochSeconds(){struct timeval tv;gettimeofday(&tv,nullptr);return (double)tv.tv_sec+(double)tv.tv_usec/1000000.0;}
static void recordCloudRange(){double t=epochSeconds();if(t<1700000000.0||NODE_ID==4||report.tx!=4||report.rx!=NODE_ID||!isfinite(report.range)||report.range<=.03f||report.range>=100)return;
 portENTER_CRITICAL(&sampleMux);sampleRing[sampleHead]={report.seq,t,report.range};sampleHead=(sampleHead+1)%SAMPLE_CAP;if(sampleCount<SAMPLE_CAP)sampleCount++;portEXIT_CRITICAL(&sampleMux);
}
static uint32_t cloudCycle=0,cloudSlotAt=0;static uint8_t cloudSlot=0;
 uint32_t activeSeq=0,sessionAt=0,helloAt=0; uint8_t peer=255,phase=0,txType=0;uint64_t pTx,rRx,fTx,pRx,rTx,fRx;
// phases: 1 initiator awaiting response, 2 responder awaiting final,
// 3 responder awaiting stamp packet, 4 initiator sending final/stamps.
void listen(){DW1000.newReceive();DW1000.setDefaults();DW1000.receivePermanently(false);DW1000.startReceive();}
void sendFrame(uint8_t type,uint8_t dst,uint32_t seq,uint64_t a=0,uint64_t b=0,uint64_t c=0);
void sendFrame(uint8_t type,uint8_t dst,uint32_t seq,uint64_t a,uint64_t b,uint64_t c){
 Frame f={0x5542,type,NODE_ID,dst,seq,a,b,c};txType=type;gotTx=false;DW1000.newTransmit();DW1000.setDefaults();DW1000.setData((byte*)&f,sizeof(f));DW1000.startTransmit();
}
void sendReport(){if(CLOUD_MODE){if(haveRange)recordCloudRange();haveRange=false;return;}if(haveRange && isfinite(report.range) && WiFi.status()==WL_CONNECTED){udp.beginPacket(serverIP,SERVER_PORT);udp.write((uint8_t*)&report,sizeof(report));udp.endPacket();}haveRange=false;}
void resetSession(){phase=0;peer=255;haveRange=false;txType=0;gotRx=gotTx=gotErr=false;listen();}
// Standard CA trust roots for HTTPS (never use setInsecure). If a custom domain uses
// another CA, append its verified root to this PEM bundle.
static const char CLOUD_CA[] PROGMEM = R"UWBCA(
-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF+
0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX6U
A5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq+sW
T8KOEUt+zwvo/7V3LvSye0rgTBIlDHCNAymg4VMk7BPZ7hm/ELNKjD+Jo2FR3qyH
B5T0Y3HsLuJvW5iB4YlcNHlsdu87kGJ55tukmi8mxdAQ4Q7e2RCOFvu396j3x+UC
B5iPNgiV5+I3lg02dZ77DnKxHZu8A/lJBdiB3QW0KtZB6awBdpUKD9jf1b0SHzUv
KBds0pjBqAlkd25HN7rOrFleaJ1/ctaJxQZBKT5ZPt0m9STJEadao0xAH0ahmbWn
OlFuhjuefXKnEgV4We0+UXgVCwOPjdAvBbI+e0ocS3MFEvzG6uBQE3xDk3SzynTn
jh8BCNAw1FtxNrQHusEwMFxIt4I7mKZ9YIqioymCzLq9gwQbooMDQaHWBfEbwrbw
qHyGO0aoSCqI3Haadr8faqU9GY/rOPNk3sgrDQoo//fb4hVC1CLQJ13hef4Y53CI
rU7m2Ys6xt0nUW7/vGT1M0NPAgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNV
HRMBAf8EBTADAQH/MB0GA1UdDgQWBBR5tFnme7bl5AFzgAiIyBpY9umbbjANBgkq
hkiG9w0BAQsFAAOCAgEAVR9YqbyyqFDQDLHYGmkgJykIrGF1XIpu+ILlaS/V9lZL
ubhzEFnTIZd+50xx+7LSYK05qAvqFyFWhfFQDlnrzuBZ6brJFe+GnY+EgPbk6ZGQ
3BebYhtF8GaV0nxvwuo77x/Py9auJ/GpsMiu/X1+mvoiBOv/2X/qkSsisRcOj/KK
NFtY2PwByVS5uCbMiogziUwthDyC3+6WVwW6LLv3xLfHTjuCvjHIInNzktHCgKQ5
ORAzI4JMPJ+GslWYHb4phowim57iaztXOoJwTdwJx4nLCgdNbOhdjsnvzqvHu7Ur
TkXWStAmzOVyyghqpZXjFaH3pO3JLF+l+/+sKAIuvtd7u+Nxe5AW0wdeRlN8NwdC
jNPElpzVmbUq4JUagEiuTDkHzsxHpFKVK7q4+63SM1N95R1NbdWhscdCb+ZAJzVc
oyi3B43njTOQ5yOf+1CceWxG1bQVs5ZufpsMljq4Ui0/1lvh+wjChP4kqKOJ2qxq
4RgqsahDYVvTH9w7jXbyLeiNdd8XM2w9U/t7y0Ff/9yi0GE44Za4rF2LN9d11TPA
mRGunUHBcnWEvgJBQl9nJEiU0Zsnvgc/ubhPgXRR4Xq37Z0j4r7g1SgEEzwxA57d
emyPxgcYxn/eR44/KJ4EBs+lVDR3veyJm+kXQ99b21/+jh5Xos1AnX5iItreGCc=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICGzCCAaGgAwIBAgIQQdKd0XLq7qeAwSxs6S+HUjAKBggqhkjOPQQDAzBPMQsw
CQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJuZXQgU2VjdXJpdHkgUmVzZWFyY2gg
R3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBYMjAeFw0yMDA5MDQwMDAwMDBaFw00
MDA5MTcxNjAwMDBaME8xCzAJBgNVBAYTAlVTMSkwJwYDVQQKEyBJbnRlcm5ldCBT
ZWN1cml0eSBSZXNlYXJjaCBHcm91cDEVMBMGA1UEAxMMSVNSRyBSb290IFgyMHYw
EAYHKoZIzj0CAQYFK4EEACIDYgAEzZvVn4CDCuwJSvMWSj5cz3es3mcFDR0HttwW
+1qLFNvicWDEukWVEYmO6gbf9yoWHKS5xcUy4APgHoIYOIvXRdgKam7mAHf7AlF9
ItgKbppbd9/w+kHsOdx1ymgHDB/qo0IwQDAOBgNVHQ8BAf8EBAMCAQYwDwYDVR0T
AQH/BAUwAwEB/zAdBgNVHQ4EFgQUfEKWrt5LSDv6kviejM9ti6lyN5UwCgYIKoZI
zj0EAwMDaAAwZQIwe3lORlCEwkSHRhtFcP9Ymd70/aTSVaYgLXTWNLxBo1BfASdW
tL4ndQavEi51mI38AjEAi/V3bNTIZargCyzuFJ0nN6T5U6VR5CmD1/iQMVtCnwr1
/q4AaOeMSQ+2b1tbFfLn
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIFVzCCAz+gAwIBAgINAgPlk28xsBNJiGuiFzANBgkqhkiG9w0BAQwFADBHMQsw
CQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZpY2VzIExMQzEU
MBIGA1UEAxMLR1RTIFJvb3QgUjEwHhcNMTYwNjIyMDAwMDAwWhcNMzYwNjIyMDAw
MDAwWjBHMQswCQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZp
Y2VzIExMQzEUMBIGA1UEAxMLR1RTIFJvb3QgUjEwggIiMA0GCSqGSIb3DQEBAQUA
A4ICDwAwggIKAoICAQC2EQKLHuOhd5s73L+UPreVp0A8of2C+X0yBoJx9vaMf/vo
27xqLpeXo4xL+Sv2sfnOhB2x+cWX3u+58qPpvBKJXqeqUqv4IyfLpLGcY9vXmX7w
Cl7raKb0xlpHDU0QM+NOsROjyBhsS+z8CZDfnWQpJSMHobTSPS5g4M/SCYe7zUjw
TcLCeoiKu7rPWRnWr4+wB7CeMfGCwcDfLqZtbBkOtdh+JhpFAz2weaSUKK0Pfybl
qAj+lug8aJRT7oM6iCsVlgmy4HqMLnXWnOunVmSPlk9orj2XwoSPwLxAwAtcvfaH
szVsrBhQf4TgTM2S0yDpM7xSma8ytSmzJSq0SPly4cpk9+aCEI3oncKKiPo4Zor8
Y/kB+Xj9e1x3+naH+uzfsQ55lVe0vSbv1gHR6xYKu44LtcXFilWr06zqkUspzBmk
MiVOKvFlRNACzqrOSbTqn3yDsEB750Orp2yjj32JgfpMpf/VjsPOS+C12LOORc92
wO1AK/1TD7Cn1TsNsYqiA94xrcx36m97PtbfkSIS5r762DL8EGMUUXLeXdYWk70p
aDPvOmbsB4om3xPXV2V4J95eSRQAogB/mqghtqmxlbCluQ0WEdrHbEg8QOB+DVrN
VjzRlwW5y0vtOUucxD/SVRNuJLDWcfr0wbrM7Rv1/oFB2ACYPTrIrnqYNxgFlQID
AQABo0IwQDAOBgNVHQ8BAf8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4E
FgQU5K8rJnEaK0gnhS9SZizv8IkTcT4wDQYJKoZIhvcNAQEMBQADggIBAJ+qQibb
C5u+/x6Wki4+omVKapi6Ist9wTrYggoGxval3sBOh2Z5ofmmWJyq+bXmYOfg6LEe
QkEzCzc9zolwFcq1JKjPa7XSQCGYzyI0zzvFIoTgxQ6KfF2I5DUkzps+GlQebtuy
h6f88/qBVRRiClmpIgUxPoLW7ttXNLwzldMXG+gnoot7TiYaelpkttGsN/H9oPM4
7HLwEXWdyzRSjeZ2axfG34arJ45JK3VmgRAhpuo+9K4l/3wV3s6MJT/KYnAK9y8J
ZgfIPxz88NtFMN9iiMG1D53Dn0reWVlHxYciNuaCp+0KueIHoI17eko8cdLiA6Ef
MgfdG+RCzgwARWGAtQsgWSl4vflVy2PFPEz0tv/bal8xa5meLMFrUKTX5hgUvYU/
Z6tGn6D/Qqc6f1zLXbBwHSs09dR2CQzreExZBfMzQsNhFRAbd03OIozUhfJFfbdT
6u9AWpQKXCBfTkBdYiJ23//OYb2MI3jSNwLgjt7RETeJ9r/tSQdirpLsQBqvFAnZ
0E6yove+7u7Y/9waLd64NnHi/Hm3lCXRSHNboTXns5lndcEZOitHTtNCjv0xyBZm
2tIMPNuzjsmhDYAPexZ3FL//2wmUspO8IFgV6dtxQ/PeEMMA3KgqlbbC1j+Qa3bb
bP6MvPJwNQzcmRk13NfIRmPVNnGuV/u3gm3c
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIFVzCCAz+gAwIBAgINAgPlrsWNBCUaqxElqjANBgkqhkiG9w0BAQwFADBHMQsw
CQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZpY2VzIExMQzEU
MBIGA1UEAxMLR1RTIFJvb3QgUjIwHhcNMTYwNjIyMDAwMDAwWhcNMzYwNjIyMDAw
MDAwWjBHMQswCQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZp
Y2VzIExMQzEUMBIGA1UEAxMLR1RTIFJvb3QgUjIwggIiMA0GCSqGSIb3DQEBAQUA
A4ICDwAwggIKAoICAQDO3v2m++zsFDQ8BwZabFn3GTXd98GdVarTzTukk3LvCvpt
nfbwhYBboUhSnznFt+4orO/LdmgUud+tAWyZH8QiHZ/+cnfgLFuv5AS/T3KgGjSY
6Dlo7JUle3ah5mm5hRm9iYz+re026nO8/4Piy33B0s5Ks40FnotJk9/BW9BuXvAu
MC6C/Pq8tBcKSOWIm8Wba96wyrQD8Nr0kLhlZPdcTK3ofmZemde4wj7I0BOdre7k
RXuJVfeKH2JShBKzwkCX44ofR5GmdFrS+LFjKBC4swm4VndAoiaYecb+3yXuPuWg
f9RhD1FLPD+M2uFwdNjCaKH5wQzpoeJ/u1U8dgbuak7MkogwTZq9TwtImoS1mKPV
+3PBV2HdKFZ1E66HjucMUQkQdYhMvI35ezzUIkgfKtzra7tEscszcTJGr61K8Yzo
dDqs5xoic4DSMPclQsciOzsSrZYuxsN2B6ogtzVJV+mSSeh2FnIxZyuWfoqjx5RW
Ir9qS34BIbIjMt/kmkRtWVtd9QCgHJvGeJeNkP+byKq0rxFROV7Z+2et1VsRnTKa
G73VululycslaVNVJ1zgyjbLiGH7HrfQy+4W+9OmTN6SpdTi3/UGVN4unUu0kzCq
gc7dGtxRcw1PcOnlthYhGXmy5okLdWTK1au8CcEYof/UVKGFPP0UJAOyh9OktwID
AQABo0IwQDAOBgNVHQ8BAf8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4E
FgQUu//KjiOfT5nK2+JopqUVJxce2Q4wDQYJKoZIhvcNAQEMBQADggIBAB/Kzt3H
vqGf2SdMC9wXmBFqiN495nFWcrKeGk6c1SuYJF2ba3uwM4IJvd8lRuqYnrYb/oM8
0mJhwQTtzuDFycgTE1XnqGOtjHsB/ncw4c5omwX4Eu55MaBBRTUoCnGkJE+M3DyC
B19m3H0Q/gxhswWV7uGugQ+o+MePTagjAiZrHYNSVc61LwDKgEDg4XSsYPWHgJ2u
NmSRXbBoGOqKYcl3qJfEycel/FVL8/B/uWU9J2jQzGv6U53hkRrJXRqWbTKH7QMg
yALOWr7Z6v2yTcQvG99fevX4i8buMTolUVVnjWQye+mew4K6Ki3pHrTgSAai/Gev
HyICc/sgCq+dVEuhzf9gR7A/Xe8bVr2XIZYtCtFenTgCR2y59PYjJbigapordwj6
xLEokCZYCDzifqrXPW+6MYgKBesntaFJ7qBFVHvmJ2WZICGoo7z7GJa7Um8M7YNR
TOlZ4iBgxcJlkoKM8xAfDoqXvneCbT+PHV28SSe9zE8P4c52hgQjxcCMElv924Sg
JPFI/2R80L5cFtHvma3AH/vLrrw4IgYmZNralw4/KBVEqE8AyvCazM90arQ+POuV
7LXTWtiBmelDGDfrs7vRWGJB82bSj6p4lVQgw1oudCvV0b4YacCs1aTPObpRhANl
6WLAYv7YTVWW4tAR+kg0Eeye7QUd5MjWHYbL
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICCTCCAY6gAwIBAgINAgPluILrIPglJ209ZjAKBggqhkjOPQQDAzBHMQswCQYD
VQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZpY2VzIExMQzEUMBIG
A1UEAxMLR1RTIFJvb3QgUjMwHhcNMTYwNjIyMDAwMDAwWhcNMzYwNjIyMDAwMDAw
WjBHMQswCQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZpY2Vz
IExMQzEUMBIGA1UEAxMLR1RTIFJvb3QgUjMwdjAQBgcqhkjOPQIBBgUrgQQAIgNi
AAQfTzOHMymKoYTey8chWEGJ6ladK0uFxh1MJ7x/JlFyb+Kf1qPKzEUURout736G
jOyxfi//qXGdGIRFBEFVbivqJn+7kAHjSxm65FSWRQmx1WyRRK2EE46ajA2ADDL2
4CejQjBAMA4GA1UdDwEB/wQEAwIBhjAPBgNVHRMBAf8EBTADAQH/MB0GA1UdDgQW
BBTB8Sa6oC2uhYHP0/EqEr24Cmf9vDAKBggqhkjOPQQDAwNpADBmAjEA9uEglRR7
VKOQFhG/hMjqb2sXnh5GmCCbn9MN2azTL818+FsuVbu/3ZL3pAzcMeGiAjEA/Jdm
ZuVDFhOD3cffL74UOO0BzrEXGhF16b0DjyZ+hOXJYKaV11RZt+cRLInUue4X
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICCTCCAY6gAwIBAgINAgPlwGjvYxqccpBQUjAKBggqhkjOPQQDAzBHMQswCQYD
VQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZpY2VzIExMQzEUMBIG
A1UEAxMLR1RTIFJvb3QgUjQwHhcNMTYwNjIyMDAwMDAwWhcNMzYwNjIyMDAwMDAw
WjBHMQswCQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZpY2Vz
IExMQzEUMBIGA1UEAxMLR1RTIFJvb3QgUjQwdjAQBgcqhkjOPQIBBgUrgQQAIgNi
AATzdHOnaItgrkO4NcWBMHtLSZ37wWHO5t5GvWvVYRg1rkDdc/eJkTBa6zzuhXyi
QHY7qca4R9gq55KRanPpsXI5nymfopjTX15YhmUPoYRlBtHci8nHc8iMai/lxKvR
HYqjQjBAMA4GA1UdDwEB/wQEAwIBhjAPBgNVHRMBAf8EBTADAQH/MB0GA1UdDgQW
BBSATNbrdP9JNqPV2Py1PsVq8JQdjDAKBggqhkjOPQQDAwNpADBmAjEA6ED/g94D
9J+uHXqnLrmvT/aDHQ4thQEd0dlq7A/Cr8deVl5c1RxYIigL9zC2L7F8AjEA8GE8
p/SgguMh1YQdc4acLa/KNJvxn7kjNuK8YAOdgLOaVsjh4rsUecrNIdSUtUlD
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIDrzCCApegAwIBAgIQCDvgVpBCRrGhdWrJWZHHSjANBgkqhkiG9w0BAQUFADBh
MQswCQYDVQQGEwJVUzEVMBMGA1UEChMMRGlnaUNlcnQgSW5jMRkwFwYDVQQLExB3
d3cuZGlnaWNlcnQuY29tMSAwHgYDVQQDExdEaWdpQ2VydCBHbG9iYWwgUm9vdCBD
QTAeFw0wNjExMTAwMDAwMDBaFw0zMTExMTAwMDAwMDBaMGExCzAJBgNVBAYTAlVT
MRUwEwYDVQQKEwxEaWdpQ2VydCBJbmMxGTAXBgNVBAsTEHd3dy5kaWdpY2VydC5j
b20xIDAeBgNVBAMTF0RpZ2lDZXJ0IEdsb2JhbCBSb290IENBMIIBIjANBgkqhkiG
9w0BAQEFAAOCAQ8AMIIBCgKCAQEA4jvhEXLeqKTTo1eqUKKPC3eQyaKl7hLOllsB
CSDMAZOnTjC3U/dDxGkAV53ijSLdhwZAAIEJzs4bg7/fzTtxRuLWZscFs3YnFo97
nh6Vfe63SKMI2tavegw5BmV/Sl0fvBf4q77uKNd0f3p4mVmFaG5cIzJLv07A6Fpt
43C/dxC//AH2hdmoRBBYMql1GNXRor5H4idq9Joz+EkIYIvUX7Q6hL+hqkpMfT7P
T19sdl6gSzeRntwi5m3OFBqOasv+zbMUZBfHWymeMr/y7vrTC0LUq7dBMtoM1O/4
gdW7jVg/tRvoSSiicNoxBN33shbyTApOB6jtSj1etX+jkMOvJwIDAQABo2MwYTAO
BgNVHQ8BAf8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4EFgQUA95QNVbR
TLtm8KPiGxvDl7I90VUwHwYDVR0jBBgwFoAUA95QNVbRTLtm8KPiGxvDl7I90VUw
DQYJKoZIhvcNAQEFBQADggEBAMucN6pIExIK+t1EnE9SsPTfrgT1eXkIoyQY/Esr
hMAtudXH/vTBH1jLuG2cenTnmCmrEbXjcKChzUyImZOMkXDiqw8cvpOp/2PV5Adg
06O/nVsJ8dWO41P0jmP6P6fbtGbfYmbW0W5BjfIttep3Sp+dWOIrWcBAI+0tKIJF
PnlUkiaY4IBIqDfv8NZ5YBberOgOzW6sRBc4L0na4UU+Krk2U886UAb3LujEV0ls
YSEY1QSteDwsOoBrp+uvFRTp2InBuThs4pFsiv9kuXclVzDAGySj4dzp30d8tbQk
CAUw7C29C79Fv1C5qfPrmAESrciIxpg0X40KPMbp1ZWVbd4=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIDjjCCAnagAwIBAgIQAzrx5qcRqaC7KGSxHQn65TANBgkqhkiG9w0BAQsFADBh
MQswCQYDVQQGEwJVUzEVMBMGA1UEChMMRGlnaUNlcnQgSW5jMRkwFwYDVQQLExB3
d3cuZGlnaWNlcnQuY29tMSAwHgYDVQQDExdEaWdpQ2VydCBHbG9iYWwgUm9vdCBH
MjAeFw0xMzA4MDExMjAwMDBaFw0zODAxMTUxMjAwMDBaMGExCzAJBgNVBAYTAlVT
MRUwEwYDVQQKEwxEaWdpQ2VydCBJbmMxGTAXBgNVBAsTEHd3dy5kaWdpY2VydC5j
b20xIDAeBgNVBAMTF0RpZ2lDZXJ0IEdsb2JhbCBSb290IEcyMIIBIjANBgkqhkiG
9w0BAQEFAAOCAQ8AMIIBCgKCAQEAuzfNNNx7a8myaJCtSnX/RrohCgiN9RlUyfuI
2/Ou8jqJkTx65qsGGmvPrC3oXgkkRLpimn7Wo6h+4FR1IAWsULecYxpsMNzaHxmx
1x7e/dfgy5SDN67sH0NO3Xss0r0upS/kqbitOtSZpLYl6ZtrAGCSYP9PIUkY92eQ
q2EGnI/yuum06ZIya7XzV+hdG82MHauVBJVJ8zUtluNJbd134/tJS7SsVQepj5Wz
tCO7TG1F8PapspUwtP1MVYwnSlcUfIKdzXOS0xZKBgyMUNGPHgm+F6HmIcr9g+UQ
vIOlCsRnKPZzFBQ9RnbDhxSJITRNrw9FDKZJobq7nMWxM4MphQIDAQABo0IwQDAP
BgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBhjAdBgNVHQ4EFgQUTiJUIBiV
5uNu5g/6+rkS7QYXjzkwDQYJKoZIhvcNAQELBQADggEBAGBnKJRvDkhj6zHd6mcY
1Yl9PMWLSn/pvtsrF9+wX3N3KjITOYFnQoQj8kVnNeyIv/iPsGEMNKSuIEyExtv4
NeF22d+mQrvHRAiGfzZ0JFrabA0UWTW98kndth/Jsw1HKj2ZL7tcu7XUIOGZX1NG
Fdtom/DzMNU+MeKNhJ7jitralj41E6Vf8PlwUHBHQRFXGU7Aj64GxJUTFy8bJZ91
8rGOmaFvE7FBcf6IKshPECBV1/MUReXgRPTqh5Uykw7+U0b6LJ3/iyK5S9kJRaTe
pLiaWN0bfVKfjllDiIGknibVb63dDcY3fe0Dkhvld1927jyNxF1WW6LZZm6zNTfl
MrY=
-----END CERTIFICATE-----
)UWBCA";
static void cloudTask(void*) {
 CloudSample samples[SAMPLE_CAP];Feedback last={};bool have=false;
 configTime(0,0,"pool.ntp.org","time.google.com","time.cloudflare.com");
 for(;;){
  if(WiFi.status()==WL_CONNECTED && epochSeconds()>1700000000.0){
   unsigned n;portENTER_CRITICAL(&sampleMux);n=sampleCount;for(unsigned i=0;i<n;i++)samples[i]=sampleRing[(sampleHead+SAMPLE_CAP-n+i)%SAMPLE_CAP];portEXIT_CRITICAL(&sampleMux);
   const double now=epochSeconds();String payload;payload.reserve(6000);payload="{\"id\":";payload+=NODE_ID;payload+=",\"ack\":";if(have)payload+=String(last.seq);else payload+="null";payload+=",\"samples\":[";
   bool first=true;for(unsigned i=0;i<n;i++){const auto &r=samples[i];if(now-r.t>60||r.t>now+2)continue;if(!first)payload+=',';first=false;char row[110];snprintf(row,sizeof(row),"{\"seq\":%lu,\"t\":%.3f,\"d\":%.6f}",(unsigned long)r.seq,r.t,(double)r.d);payload+=row;}payload+="]}";
   WiFiClientSecure client;client.setCACert(CLOUD_CA);client.setHandshakeTimeout(8);HTTPClient http;
   const String url=String(CLOUD_URL)+"/api/device";
   if(http.begin(client,url)){http.setConnectTimeout(5000);http.setTimeout(12000);http.addHeader("Content-Type","application/json");http.addHeader("Authorization",String("Bearer ")+DEVICE_TOKEN);http.addHeader("X-UWB-Id",String(NODE_ID));int code=http.POST(payload);
    if(code==200){String body=http.getString();Feedback f;if(body.length()<192&&parseFeedback(body.c_str(),f)&&newerFeedback(f,last,have)){f.receivedMs=millis();last=f;have=true;if(displayQueue)xQueueOverwrite(displayQueue,&f);}}
    else Serial.printf("Cloud HTTP %d (board %d)\n",code,NODE_ID);
    http.end();
   }
  }
  vTaskDelay(pdMS_TO_TICKS(CLOUD_INTERVAL_MS));
 }
}

void setup(){
 Serial.begin(115200);SPI.begin();DW1000.begin(PIN_IRQ,PIN_RST);DW1000.select(PIN_SS);DW1000.newConfiguration();DW1000.setDefaults();DW1000.setDeviceAddress(NODE_ID+1);DW1000.setNetworkId(10);DW1000.enableMode(DW1000.MODE_LONGDATA_FAST_ACCURACY);DW1000.setFrameFilter(false);DW1000.commitConfiguration();DW1000.setAntennaDelay(ANTENNA_DELAY);
 DW1000.attachReceivedHandler(rxISR);DW1000.attachSentHandler(txISR);DW1000.attachReceiveFailedHandler(errISR);DW1000.attachReceiveTimeoutHandler(errISR);DW1000.attachErrorHandler(errISR);listen();
 WiFi.mode(WIFI_STA);WiFi.setAutoReconnect(true);WiFi.setSleep(false);WiFi.begin(WIFI_SSID,WIFI_PASSWORD);if(!CLOUD_MODE){serverIP.fromString(SERVER_IP);udp.begin(NODE_PORT);}Serial.printf("%s %d\n",NODE_ID==4?"TAG":"ANCHOR",NODE_ID);
 displayQueue=xQueueCreate(1,sizeof(Feedback)); if(displayQueue && xTaskCreatePinnedToCore(oledTask,"oled",4096,nullptr,1,nullptr,0)!=pdPASS){vQueueDelete(displayQueue);displayQueue=nullptr;}
 if(CLOUD_MODE){cloudCycle=esp_random();cloudSlotAt=millis();if(xTaskCreatePinnedToCore(cloudTask,"cloud",16384,nullptr,1,nullptr,0)!=pdPASS)Serial.println("Cloud task creation failed");}
}
void loop(){
 if(gotTx){gotTx=false;uint64_t t=stamp(0x17);uint8_t type=txType;txType=0;listen();
  if(type==1)pTx=t;else if(type==2)rTx=t;else if(type==3){fTx=t;delay(3);sendFrame(4,peer,activeSeq,pTx,rRx,fTx);}else if(type==4){phase=0;peer=255;}
 }
 if(gotRx){gotRx=false;Frame f;uint64_t t=stamp(0x15);if(DW1000.getDataLength()!=sizeof(f)){listen();}else{
  DW1000.getData((byte*)&f,sizeof(f));
  if(f.magic!=0x5542||f.dst!=NODE_ID||f.src==NODE_ID||(f.src!=0&&f.src!=1&&f.src!=2&&f.src!=4)){listen();}
  else if(f.type==1 && phase==0 && (!CLOUD_MODE || (NODE_ID!=4 && f.src==4))){activeSeq=f.seq;peer=f.src;sessionAt=millis();pRx=t;memset(&report,0,sizeof(report));memcpy(report.magic,"RNG1",4);report.seq=f.seq;report.tx=f.src;report.rx=NODE_ID;report.range=NAN;haveRange=true;phase=2;delay(3);sendFrame(2,peer,activeSeq);}
  else if(f.seq==activeSeq && f.src==peer && f.type==2 && phase==1){rRx=t;phase=4;delay(3);sendFrame(3,peer,activeSeq);}
  else if(f.seq==activeSeq && f.src==peer && f.type==3 && phase==2){fRx=t;phase=3;listen();}
  else if(f.seq==activeSeq && f.src==peer && f.type==4 && phase==3){
   double m=rangeFromTimestamps(f.t1,f.t2,f.t3,pRx,rTx,fRx);
   if(isfinite(m)&&m>0&&m<100)report.range=m;listen();sendReport();phase=0;peer=255;
  }else listen();
 }}
 if(gotErr){gotErr=false;if(!txType)listen();}
 if(phase && millis()-sessionAt>45)resetSession();
 if(CLOUD_MODE && NODE_ID==4 && phase==0 && (uint32_t)(millis()-cloudSlotAt)>=RADIO_SLOT_MS){
  cloudSlotAt=millis();if(cloudSlot==0)cloudCycle++;activeSeq=cloudCycle;peer=cloudSlot;cloudSlot=(cloudSlot+1)%3;sessionAt=millis();phase=1;sendFrame(1,peer,activeSeq);
 }
 if(!CLOUD_MODE && WiFi.status()==WL_CONNECTED){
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
