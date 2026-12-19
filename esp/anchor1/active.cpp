// Active implementation selected at boot by dual-mode controller.
#include "Arduino.h"
#include "dual_mode.h"
#include "esp_system.h"
#include "WiFi.h"
#include "WebServer.h"
#include "Wire.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <initializer_list>
#include "src/DW1000/DW1000Ranging.h"
#include <math.h>
#define NODE_ID 1
#define WIFI_SSID "P412"
#define WIFI_PASSWORD "987654321"
#define WEB_ORIGIN "https://uwb-phi.vercel.app"
#define PIN_RST 25
#define PIN_IRQ 34
#define PIN_SS 27
#define ANTENNA_DELAY 16384
#define OLED_SDA 21
#define OLED_SCL 22
// ---------- OLED ----------
#define OLED_W 128
#define OLED_PAGES 8
static uint8_t oledAddr = 0;
static uint8_t fb[OLED_W * OLED_PAGES];
static uint8_t sentFb[OLED_W * OLED_PAGES];
static uint8_t sentPages=0;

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
    if ((sentPages & (1u<<p)) && memcmp(fb+p*OLED_W,sentFb+p*OLED_W,OLED_W)==0) continue;
    // Invalidate before writing: a partial I2C failure must be retried.
    sentPages &= ~(1u<<p);
    if (!oledCmd(0xB0 | p) || !oledCmd(0x00) || !oledCmd(0x10)) return;
    for (uint8_t col = 0; col < OLED_W; col += 16) {
      Wire.beginTransmission(oledAddr);
      Wire.write((uint8_t)0x40);
      for (uint8_t i = 0; i < 16; ++i) Wire.write(fb[p * OLED_W + col + i]);
      if (Wire.endTransmission() != 0) return;
    }
    memcpy(sentFb+p*OLED_W,fb+p*OLED_W,OLED_W);
    sentPages |= (1u<<p);
  }
}

static uint8_t centerBig(const char* s) {
  const uint16_t w = (uint16_t)strlen(s) * 12;
  return (w >= OLED_W) ? 0 : (uint8_t)((OLED_W - w) / 2);
}



// Mirror the known-working standalone Anchor/Tag range display. Only the
// display task touches I2C, never the ranging callback. Protect the two fields
// as one snapshot across the ESP32 cores.
static portMUX_TYPE displayRangeMux=portMUX_INITIALIZER_UNLOCKED;
static float displayRange=0;
static uint32_t displayRangeAt=0;
static int displayPeer=-1;
static bool displayHaveRange=false;
static void rememberDisplayRange(float z,int peer){portENTER_CRITICAL(&displayRangeMux);displayRange=z;displayRangeAt=millis();displayPeer=peer;displayHaveRange=true;portEXIT_CRITICAL(&displayRangeMux);}
static void forgetDisplayPeer(int peer){portENTER_CRITICAL(&displayRangeMux);if(displayPeer==peer)displayHaveRange=false;portEXIT_CRITICAL(&displayRangeMux);}
static void activeDisplayTask(void*) {
 if(!oledBegin()){vTaskDelete(nullptr);return;}
 for(;;){
  memset(fb,0,sizeof(fb));char line[28];
  if(hybridBoot)snprintf(line,sizeof(line),"MODE 6 NODE %d",NODE_ID);
 else if(sensingBoot)snprintf(line,sizeof(line),"MOTION NODE %d",NODE_ID);
  else snprintf(line,sizeof(line),fixedBoot?"MODE 5 %s %d":"MODE 1 %s %d",NODE_ID==selectedTag?"TAG":"ANCHOR",NODE_ID);
  oledText(0,0,line);oledText(2,0,WiFi.status()==WL_CONNECTED?"WIFI CONNECTED":"CONNECTING WIFI");
  String ip=WiFi.localIP().toString();oledText(4,0,ip.c_str());
  float z;uint32_t at;bool have;int peer;portENTER_CRITICAL(&displayRangeMux);z=displayRange;at=displayRangeAt;have=displayHaveRange;peer=displayPeer;portEXIT_CRITICAL(&displayRangeMux);
  if(!sensingBoot&&have&&millis()-at<3000)snprintf(line,sizeof(line),"N%d %.2f M",peer,z);
  else snprintf(line,sizeof(line),"%s",sensingBoot?"DE TAI 5 / UWB":"WAITING RANGE");
  oledText(6,0,line);oledFlush();vTaskDelay(pdMS_TO_TICKS(1000));
 }
}
WebServer server(80);
struct Reading {unsigned long seq,at; float range, rx, fp, quality; bool online;};
Reading readings[3]={}; byte pendingAddr[2]; bool pendingCaptured=false; unsigned long pendingAt=0, bootId=0;
static bool scalarProfile(){return fixedBoot && !sensingBoot;}
static float pendingRx=NAN,pendingFp=NAN,pendingQuality=NAN;
static unsigned long peersFound=0,peersLost=0;
static int peerId(const byte* a){if(!a||a[1]!=0xA5||a[0]<1||a[0]>5||a[0]==4)return -1;int id=a[0]-1;if(id==NODE_ID)return -1;return NODE_ID==selectedTag?(anchorSlot(id)>=0?id:-1):(id==selectedTag?id:-1);}
// Same discovery and inactive callbacks as the standalone reference sketches.
static void onPeerFound(DW1000Device* dev){if(!sensingBoot&&dev&&peerId(dev->getByteShortAddress())>=0)++peersFound;}
static void onPeerLost(DW1000Device* dev){
 if(sensingBoot||!dev)return;int id=peerId(dev->getByteShortAddress());if(id<0)return;
 ++peersLost;forgetDisplayPeer(id);
 if(NODE_ID==selectedTag){auto& r=readings[anchorSlot(id)];r.online=false;r.rx=r.fp=r.quality=NAN;
  if(pendingCaptured&&pendingAddr[0]==id+1){pendingCaptured=false;}}
}
void activeCaptureReport(const byte* a){
 pendingCaptured=false;if(!scalarProfile())return;
 if(NODE_ID!=selectedTag||peerId(a)<0)return;
 pendingAddr[0]=a[0];pendingAddr[1]=a[1];pendingRx=pendingFp=pendingQuality=NAN;
 DW1000.getActiveRxMetrics(pendingRx,pendingFp,pendingQuality);
 pendingAt=millis();pendingCaptured=true;
}
void onRange(){
 if(sensingBoot)return;auto* dev=DW1000Ranging.getDistantDevice();
 if(!dev){pendingCaptured=false;return;}
 float z=dev->getRange();byte* a=dev->getByteShortAddress();int id=peerId(a);
 if(id<0||!isfinite(z)||z<=0||z>100){pendingCaptured=false;return;}
 rememberDisplayRange(z,id);if(NODE_ID!=selectedTag)return;
 auto& r=readings[anchorSlot(id)];r.seq++;r.at=millis();r.range=z;r.online=true;
 bool matched=pendingCaptured&&pendingAddr[0]==a[0]&&pendingAddr[1]==a[1]&&r.at-pendingAt<40;
 r.rx=matched?pendingRx:NAN;r.fp=matched?pendingFp:NAN;r.quality=matched?pendingQuality:NAN;
 pendingCaptured=false;
}
bool permit(){String origin=server.header("Origin");if(origin.length()&&origin!=WEB_ORIGIN&&origin!="http://localhost:8000"&&origin!="http://127.0.0.1:8000"){server.send(403);return false;}if(origin.length())server.sendHeader("Access-Control-Allow-Origin",origin);server.sendHeader("Access-Control-Allow-Private-Network","true");server.sendHeader("Access-Control-Allow-Methods","GET, OPTIONS");server.sendHeader("Cache-Control","no-store");if(server.method()==HTTP_OPTIONS){server.send(204);return false;}if(server.method()!=HTTP_GET){server.send(405);return false;}return true;}
// Device-free sensing uses only TWR and scalar RX diagnostics, not CIR.
#include "motion_sensing.h"
#include "hybrid_csi.h"
void activeSetup(){Serial.begin(115200);bootId=esp_random();char address[24];snprintf(address,sizeof(address),"%02X:A5:00:00:00:00:00:01",NODE_ID+1);DW1000Ranging.initCommunication(PIN_RST,PIN_SS,PIN_IRQ);DW1000Ranging.attachNewRange(onRange);DW1000Ranging.attachNewDevice(onPeerFound);DW1000Ranging.attachBlinkDevice(onPeerFound);DW1000Ranging.attachInactiveDevice(onPeerLost);DW1000Ranging.useRangeFilter(false);DW1000.setAntennaDelay(ANTENNA_DELAY);if(!sensingBoot&&NODE_ID==selectedTag)DW1000Ranging.startAsTag(address,DW1000.MODE_LONGDATA_FAST_ACCURACY,false);else DW1000Ranging.startAsAnchor(address,DW1000.MODE_LONGDATA_FAST_ACCURACY,false);WiFi.mode(WIFI_STA);WiFi.setSleep(false);WiFi.begin(WIFI_SSID,WIFI_PASSWORD);const char* h[]={"Origin"};const char* modeHeaders[]={"Origin","X-UWB-Request"};server.collectHeaders(modeHeaders,2);registerModeEndpoint(server,hybridBoot?"hybrid":sensingBoot?"sensing":fixedBoot?"fixed":"active",NODE_ID);if(sensingBoot){DW1000Ranging.stopSensingPeer();registerSensingEndpoints();if(hybridBoot)registerHybridEndpoints();}server.on("/health",HTTP_ANY,[]{if(permit())server.send(200,"application/json",String("{\"mode\":\"")+(hybridBoot?"hybrid":sensingBoot?"sensing":fixedBoot?"fixed":"active")+"\",\"id\":"+NODE_ID+",\"tag_id\":"+selectedTag+",\"role\":\""+(sensingBoot?"fixed":NODE_ID==selectedTag?"tag":"anchor")+"\",\"radio_rev\":\"five-mode-v6-ranging\"}");});server.on("/fixed-profile",HTTP_ANY,[]{if(!motionPost())return;if(sensingBoot||NODE_ID!=selectedTag){server.send(404);return;}String enabled=server.arg("run");if(enabled!="0"&&enabled!="1"){server.send(400);return;}if(!fixedBoot){server.send(409);return;}server.send(200,"application/json","{\"ok\":true}");});server.on("/fixed-motion",HTTP_ANY,[]{if(!permit())return;if(sensingBoot||NODE_ID!=selectedTag||!scalarProfile()){server.send(409);return;}String s="{\"mode\":\"active\",\"boot\":"+String(bootId)+",\"tag_id\":"+selectedTag+",\"links\":[";bool comma=false;for(int i=0;i<3;i++){auto& r=readings[i];unsigned long age=millis()-r.at;if(!r.online||!r.seq||age>1500)continue;if(comma)s+=',';comma=true;s+="{\"anchor\":"+String(i)+",\"seq\":"+String(r.seq)+",\"age_ms\":"+String(age)+",\"range_m\":"+String(r.range,5)+",\"rx_dbm\":"+motionNumber(r.rx,3)+",\"fp_dbm\":"+motionNumber(r.fp,3)+",\"quality\":"+motionNumber(r.quality,3)+"}";}s+="]}";server.send(200,"application/json",s);});server.on("/ranges",HTTP_ANY,[]{if(!permit())return;if(sensingBoot||NODE_ID!=selectedTag){server.send(404);return;}String s="{\"mode\":\"active\",\"boot\":"+String(bootId)+",\"tag_id\":"+selectedTag+",\"links\":[";s.reserve(512);bool comma=false;for(int i=0;i<3;i++){auto& r=readings[i];unsigned long age=millis()-r.at;if(!r.online||!r.seq||age>2000)continue;if(comma)s+=',';comma=true;s+="{\"anchor\":"+String(i)+",\"seq\":"+String(r.seq)+",\"age_ms\":"+String(age)+",\"range_m\":"+String(r.range,5)+",\"cir\":null";s+='}';}s+="]}";server.send(200,"application/json",s);});WiFi.setAutoReconnect(true);server.begin();xTaskCreatePinnedToCore(activeDisplayTask,"activeOLED",4096,nullptr,1,nullptr,0);Serial.println("ACTIVE U-FusePF / DE TAI 5");}
void activeLoop(){if(serviceModeRestart())return;if(sensingBoot){if(hybridBoot)hybridTick();sensingLoop();return;}DW1000.pollInterrupt();DW1000Ranging.loop();server.handleClient();static unsigned long last=0;if(millis()-last>5000){last=millis();Serial.print("Active node ");Serial.print(NODE_ID);Serial.print(" IP ");Serial.println(WiFi.localIP());Serial.printf("Peers found=%lu lost=%lu\n",peersFound,peersLost);if(NODE_ID==selectedTag)for(int i=0;i<3;i++)Serial.printf("A%d seq=%lu range=%.2f online=%d age=%lu\n",i,readings[i].seq,readings[i].range,readings[i].online,millis()-readings[i].at);} }
