#include "dual_mode.h"
bool activeBoot=false;
static bool pending=false; static uint32_t restartAt=0;
bool readActiveMode(){Preferences n; if(n.begin("uwb-mode",true)){activeBoot=n.getBool("active",false);n.end();}return activeBoot;}
bool serviceModeRestart(){if(!pending)return false;if((int32_t)(millis()-restartAt)>=0)ESP.restart();delay(1);return true;}
void registerModeEndpoint(WebServer& s,const char* mode){
 s.on("/mode",HTTP_ANY,[&s,mode](){
 String origin=s.header("Origin");
 if(origin!="https://uwb-phi.vercel.app"&&origin!="http://localhost:8000"&&origin!="http://127.0.0.1:8000"){s.send(403,"text/plain","Origin rejected");return;}
 s.sendHeader("Access-Control-Allow-Origin",origin);s.sendHeader("Vary","Origin");s.sendHeader("Access-Control-Allow-Methods","GET, POST, OPTIONS");s.sendHeader("Access-Control-Allow-Headers","Content-Type, X-UWB-Request");s.sendHeader("Access-Control-Allow-Private-Network","true");s.sendHeader("Cache-Control","no-store");
 if(s.method()==HTTP_OPTIONS){s.send(204);return;}
 if(s.method()==HTTP_GET){s.send(200,"application/json",String("{\"mode\":\"")+mode+"\"}");return;}
 if(s.method()!=HTTP_POST||s.header("X-UWB-Request")!="1"){s.send(403);return;}
 String target=s.arg("target");if(target!="active"&&target!="passive"){s.send(400);return;}
 if(target==mode){s.send(200,"application/json","{\"ok\":true,\"reboot\":false}");return;}
 Preferences n;if(!n.begin("uwb-mode",false)){s.send(500);return;}size_t written=n.putBool("active",target=="active");n.end();if(!written){s.send(500);return;}
 s.send(200,"application/json","{\"ok\":true,\"reboot\":true}");pending=true;restartAt=millis()+500;
 });
}
