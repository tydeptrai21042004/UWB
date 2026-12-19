#pragma once
// Mode 6 only. Original ESP32, Arduino ESP32 core 2.x/3.x (IDF 4.x/5.x).
// Never process CSI in the Wi-Fi callback. Copy a bounded raw LLTF snapshot.
#include <esp_wifi.h>
#include <esp_now.h>
#include <esp_idf_version.h>
static constexpr uint8_t HYB_N=32;
static constexpr uint16_t HYB_BYTES=128;
struct HybridCapture {uint32_t seq,at;int8_t rssi,noise;uint8_t invalid;int8_t data[HYB_BYTES];};
static HybridCapture hybRows[HYB_N];
static portMUX_TYPE hybMux=portMUX_INITIALIZER_UNLOCKED;
static uint8_t hybMac[6]={},hybCount=0;
static uint32_t hybToken=0,hybUntil=0,hybSeq=0,hybDrop=0;
static bool hybArmed=false,hybReady=false,hybNow=false;
static int hybError=-1,hybRateError=-1;
static uint32_t hybInitAt=0,hybNext=0,hybSent=0,hybFailed=0,hybTxToken=0;
static uint8_t hybRemaining=0,hybOrdinal=0;
static const uint8_t hybBroadcast[]={255,255,255,255,255,255};
static void hybridRx(void*,wifi_csi_info_t* info){
 if(!info||!info->buf||info->len!=HYB_BYTES)return;
 uint32_t now=millis();
 portENTER_CRITICAL(&hybMux);
 if(hybArmed&&(int32_t)(hybUntil-now)>0&&!memcmp(hybMac,info->mac,6)){
  if(hybCount<HYB_N){auto& r=hybRows[hybCount++];r.seq=++hybSeq;r.at=now;r.rssi=info->rx_ctrl.rssi;r.noise=info->rx_ctrl.noise_floor;r.invalid=info->first_word_invalid;memcpy(r.data,info->buf,HYB_BYTES);}else ++hybDrop;
 }
 portEXIT_CRITICAL(&hybMux);
}
static void hybridInit(){
 if(WiFi.status()!=WL_CONNECTED||hybReady||millis()-hybInitAt<2000)return;
 hybInitAt=millis();
 if(!hybNow){hybError=esp_now_init();if(hybError!=ESP_OK)return;hybNow=true;}
 esp_now_peer_info_t peer={};memcpy(peer.peer_addr,hybBroadcast,6);peer.channel=0;peer.ifidx=WIFI_IF_STA;peer.encrypt=false;
 if(!esp_now_is_peer_exist(hybBroadcast)){hybError=esp_now_add_peer(&peer);if(hybError!=ESP_OK)return;}
 // Force legacy OFDM 6 Mbps, stable single LLTF layout (not 1 Mbps DSSS).
#if ESP_IDF_VERSION_MAJOR >= 6
 esp_now_rate_config_t rate={};rate.phymode=WIFI_PHY_MODE_11G;rate.rate=WIFI_PHY_RATE_6M;hybRateError=esp_now_set_peer_rate_config(hybBroadcast,&rate);
#else
 hybRateError=esp_wifi_config_espnow_rate(WIFI_IF_STA,WIFI_PHY_RATE_6M);
#endif
 if(hybRateError!=ESP_OK){hybError=hybRateError;return;}
 wifi_csi_config_t c={};c.lltf_en=true;c.htltf_en=false;c.stbc_htltf2_en=false;c.ltf_merge_en=false;c.channel_filter_en=false;c.manu_scale=false;c.shift=0;
 hybError=esp_wifi_set_csi_config(&c);if(hybError!=ESP_OK)return;
 hybError=esp_wifi_set_csi_rx_cb(hybridRx,nullptr);if(hybError!=ESP_OK)return;
 hybError=esp_wifi_set_csi(true);if(hybError!=ESP_OK)return;
 wifi_promiscuous_filter_t filter={};filter.filter_mask=WIFI_PROMIS_FILTER_MASK_MGMT;
 hybError=esp_wifi_set_promiscuous_filter(&filter);if(hybError!=ESP_OK)return;
 hybError=esp_wifi_set_promiscuous(true);hybReady=hybError==ESP_OK;
}
static void hybridTick(){
 hybridInit();if(!hybReady||!hybRemaining||WiFi.status()!=WL_CONNECTED)return;
 uint32_t now=millis();if((int32_t)(now-hybNext)<0)return;
 struct __attribute__((packed)) {uint32_t magic,token;uint8_t node,ordinal;} frame={0x36465755,hybTxToken,NODE_ID,hybOrdinal++};
 esp_err_t r=esp_now_send(hybBroadcast,(const uint8_t*)&frame,sizeof(frame));if(r==ESP_OK)++hybSent;else ++hybFailed;
 --hybRemaining;hybNext=now+45;
}
static bool hybridToken(uint32_t& token){String t=server.arg("token");if(!t.length()||t.length()>10)return false;for(unsigned i=0;i<t.length();i++)if(t[i]<'0'||t[i]>'9')return false;uint64_t v=strtoull(t.c_str(),nullptr,10);if(!v||v>0xffffffffULL)return false;token=v;return true;}
static void registerHybridEndpoints(){
 server.on("/hybrid-status",HTTP_ANY,[]{if(!permit())return;server.send(200,"application/json",String("{\"id\":")+NODE_ID+",\"boot\":"+bootId+",\"mac\":\""+WiFi.macAddress()+"\",\"channel\":"+WiFi.channel()+",\"ready\":"+(hybReady?"true":"false")+",\"error\":"+hybError+",\"rate_error\":"+hybRateError+",\"sent\":"+hybSent+",\"failed\":"+hybFailed+",\"pending\":"+hybRemaining+"}");});
 server.on("/hybrid-arm",HTTP_ANY,[]{if(!motionPost())return;uint32_t token;unsigned m[6];int n=0;String mac=server.arg("mac");if(!hybReady||!hybridToken(token)||sscanf(mac.c_str(),"%2x:%2x:%2x:%2x:%2x:%2x%n",&m[0],&m[1],&m[2],&m[3],&m[4],&m[5],&n)!=6||n!=(int)mac.length()){server.send(400);return;}portENTER_CRITICAL(&hybMux);for(int i=0;i<6;i++)hybMac[i]=(uint8_t)m[i];hybCount=0;hybDrop=0;hybToken=token;hybUntil=millis()+5000;hybArmed=true;portEXIT_CRITICAL(&hybMux);server.send(200,"application/json",String("{\"token\":")+token+"}");});
 server.on("/hybrid-burst",HTTP_ANY,[]{if(!motionPost())return;uint32_t token;int n=server.arg("count").toInt();if(!hybReady||!hybridToken(token)||n<4||n>24||hybRemaining||motionArmed){server.send(409);return;}hybTxToken=token;hybOrdinal=0;hybRemaining=n;hybNext=millis();server.send(200,"application/json",String("{\"token\":")+token+"}");});
 server.on("/hybrid-read",HTTP_ANY,[]{if(!permit())return;uint32_t token;if(!hybridToken(token)||token!=hybToken){server.send(404);return;}portENTER_CRITICAL(&hybMux);hybArmed=false;uint8_t count=hybCount;uint32_t dropped=hybDrop;portEXIT_CRITICAL(&hybMux);String out=String("{\"id\":")+NODE_ID+",\"boot\":"+bootId+",\"token\":"+token+",\"dropped\":"+dropped+",\"rows\":[";out.reserve(400+count*360);const char* hex="0123456789abcdef";char raw[HYB_BYTES*2+1];raw[HYB_BYTES*2]=0;for(int i=0;i<count;i++){const auto& r=hybRows[i];for(unsigned j=0;j<HYB_BYTES;j++){uint8_t b=r.data[j];raw[2*j]=hex[b>>4];raw[2*j+1]=hex[b&15];}if(i)out+=",";out+=String("{\"seq\":")+r.seq+",\"age_ms\":"+(millis()-r.at)+",\"rssi\":"+(int)r.rssi+",\"noise\":"+(int)r.noise+",\"invalid\":"+(r.invalid?"true":"false")+",\"raw\":\""+raw+"\"}";}out+="]}";server.send(200,"application/json",out);});
 server.on("/hybrid-stop",HTTP_ANY,[]{if(!motionPost())return;hybRemaining=0;portENTER_CRITICAL(&hybMux);hybArmed=false;portEXIT_CRITICAL(&hybMux);server.send(200,"application/json","{\"ok\":true}");});
}
