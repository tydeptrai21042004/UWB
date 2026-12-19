#include "dual_mode.h"
bool activeBoot=true;
bool fixedBoot=true;
bool sensingBoot=false;
bool lightBoot=false;
bool hybridBoot=false;
uint8_t selectedTag=4;
static bool pending=false; static uint32_t restartAt=0;
static bool knownNode(uint8_t n){return n==0||n==1||n==2||n==4;}
int anchorSlot(uint8_t node){int slot=0;for(uint8_t n=0;n<=4;n++){if(!knownNode(n)||n==selectedTag)continue;if(n==node)return slot;slot++;}return -1;}
// First boot after this firmware upgrade starts in Mode 5 / Tag 4.
// Subsequent deliberate web mode changes persist across the required reboot.
bool readActiveMode(){
 Preferences n; uint8_t cfg=64|4;
 if(n.begin("uwb-mode",true)){cfg=n.getUChar("config6",64|4);n.end();}
 selectedTag=cfg&7;
 if(!knownNode(selectedTag)||((cfg&0xF8)!=0&&(cfg&0xF8)!=8&&(cfg&0xF8)!=16&&(cfg&0xF8)!=32&&(cfg&0xF8)!=64&&(cfg&0xF8)!=128)){cfg=64|4;selectedTag=4;}
 hybridBoot=(cfg&128)!=0;
 fixedBoot=(cfg&64)!=0;lightBoot=!fixedBoot&&(cfg&32)!=0;
 sensingBoot=hybridBoot||(!fixedBoot&&!lightBoot&&(cfg&16)!=0);
 activeBoot=fixedBoot||(!lightBoot&&(sensingBoot||(cfg&8)!=0));
 return activeBoot;
}
bool serviceModeRestart(){if(!pending)return false;if((int32_t)(millis()-restartAt)>=0)ESP.restart();delay(1);return true;}
void registerModeEndpoint(WebServer& s,const char* mode,uint8_t node){
 s.on("/mode",HTTP_ANY,[&s,mode,node](){
 String origin=s.header("Origin");
 if(origin!="https://uwb-phi.vercel.app"&&origin!="http://localhost:8000"&&origin!="http://127.0.0.1:8000"){s.send(403,"text/plain","Origin rejected");return;}
 s.sendHeader("Access-Control-Allow-Origin",origin);s.sendHeader("Vary","Origin");s.sendHeader("Access-Control-Allow-Methods","GET, POST, OPTIONS");s.sendHeader("Access-Control-Allow-Headers","Content-Type, X-UWB-Request");s.sendHeader("Access-Control-Allow-Private-Network","true");s.sendHeader("Cache-Control","no-store");
 if(s.method()==HTTP_OPTIONS){s.send(204);return;}
 if(s.method()==HTTP_GET){s.send(200,"application/json",String("{\"mode\":\"")+mode+"\",\"id\":"+node+",\"tag_id\":"+selectedTag+"}");return;}
 if(s.method()!=HTTP_POST||s.header("X-UWB-Request")!="1"){s.send(403);return;}
 if(pending){s.send(409);return;}
 String target=s.arg("target"), tag=s.arg("tag");if((target!="active"&&target!="passive"&&target!="sensing"&&target!="light"&&target!="fixed"&&target!="hybrid")||(tag!="0"&&tag!="1"&&tag!="2"&&tag!="4")){s.send(400);return;}
 uint8_t nextTag=tag.toInt();
 if(target==mode&&nextTag==selectedTag){s.send(200,"application/json","{\"ok\":true,\"reboot\":false}");return;}
 Preferences n;if(!n.begin("uwb-mode",false)){s.send(500);return;}size_t written=n.putUChar("config6",(target=="hybrid"?128:target=="fixed"?64:target=="light"?32:target=="sensing"?16:target=="active"?8:0)|nextTag);n.end();if(written!=1){s.send(500);return;}
 s.send(200,"application/json","{\"ok\":true,\"reboot\":true}");pending=true;restartAt=millis()+500;
 });
}
