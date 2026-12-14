#!/usr/bin/env python3
"""Compile the actual sensing endpoint and lease/capture code with a mocked Arduino LAN/radio.
This is not an ESP32 cross-build or RF test.
"""
from pathlib import Path
import subprocess,tempfile
root=Path(__file__).resolve().parents[1]
header=(root/'anchor0/motion_sensing.h').read_text()
for folder,node in [('anchor1',1),('anchor2',2),('tag',4)]:
    assert (root/folder/'motion_sensing.h').read_text()==header
    for name in ['dual_mode.cpp','dual_mode.h','src/DW1000/DW1000Ranging.cpp','src/DW1000/DW1000Ranging.h']:
        assert (root/folder/name).read_bytes()==(root/'anchor0'/name).read_bytes()
    assert (root/folder/'active.cpp').read_text().replace(f'#define NODE_ID {node}', '#define NODE_ID 0',1)==(root/'anchor0/active.cpp').read_text()
mock=r'''
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cmath>
#include <cstdio>
#include <string>
#include <functional>
#include <map>
#include <type_traits>
using byte=uint8_t; using std::isfinite;
#define NODE_ID 0
#define WEB_ORIGIN "https://uwb-phi.vercel.app"
class String {
 std::string s;
 public: String()=default; String(const char* v):s(v){} String(const std::string& v):s(v){}
 template<class T,typename std::enable_if<std::is_arithmetic<T>::value,int>::type=0> String(T v):s(std::to_string(v)){}
 String(float v,unsigned n){char b[64];snprintf(b,sizeof(b),"%.*f",(int)n,v);s=b;}
 const char* c_str()const{return s.c_str();} unsigned length()const{return s.size();} long toInt()const{return strtol(s.c_str(),nullptr,10);} void reserve(unsigned n){s.reserve(n);} char operator[](unsigned i)const{return s[i];}
 bool operator==(const String& x)const{return s==x.s;} bool operator!=(const String& x)const{return s!=x.s;}
 String operator+(const String& x)const{return String(s+x.s);} String& operator+=(const String& x){s+=x.s;return *this;} String& operator+=(char c){s+=c;return *this;}
};
static uint32_t now=100,bootId=19;bool sensingBoot=true;uint32_t millis(){return now;} void delay(unsigned n){now+=n;}
enum {HTTP_ANY,HTTP_GET,HTTP_POST,HTTP_OPTIONS};
struct Server{int m=HTTP_POST,code=0;String body,origin=WEB_ORIGIN,auth="1";std::map<std::string,String> args;std::map<std::string,std::function<void()>> routes;
 String header(const char* k){return std::string(k)=="Origin"?origin:auth;} String arg(const char* k){return args[k];} int method(){return m;} void sendHeader(const char*,String){} void send(int c,const char* ="",String b=String()){code=c;body=b;} void on(const char* p,int,std::function<void()> f){routes[p]=f;} void handleClient(){} }server;
bool permit(){return server.m==HTTP_GET;}
struct Radio{bool live=false,tag=false;int peer=-1;void stopSensingPeer(){live=false;}void setSensingPeer(bool t,int p){live=true;tag=t;peer=p;}void pollSensingInterrupt(){} void sensingCounters(uint32_t* v){for(int i=0;i<5;i++)v[i]=0;} void loop(){}} DW1000Ranging,DW1000;
'''
main=r'''
int main(){registerSensingEndpoints();auto cmd=[&](const char* role,const char* peer,const char* token){server.m=HTTP_POST;server.args={{"role",role},{"peer",peer},{"token",token}};server.routes["/sense-role"]();};
 cmd("anchor","1","7");assert(server.code==200&&motionArmed&&!motionInitiator&&DW1000Ranging.live);
 byte good[]={2,0xA5},wrong[]={3,0xA5};sensingCaptureRange(wrong,3,-70,-75,8);assert(motionCount==0);
 sensingCaptureRange(good,3,-70,-75,8);sensingCaptureRange(good,3,NAN,NAN,NAN);sensingCaptureRange(good,-1,-70,-75,8);assert(motionCount==2);
 server.m=HTTP_GET;server.args={{"token","7"}};server.routes["/sense-read"]();assert(server.code==200&&std::string(server.body.c_str()).find("null")!=std::string::npos);
 now+=6001;sensingLoop();assert(!motionArmed&&!DW1000Ranging.live);sensingCaptureRange(good,3,-70,-75,8);assert(motionCount==2);
 cmd("tag","2","8");assert(motionArmed&&motionInitiator&&DW1000Ranging.tag);cmd("tag","1","9");assert(server.code==409);now+=2201;sensingLoop();assert(!motionArmed&&!DW1000Ranging.live);
 cmd("anchor","0","10");assert(server.code==400);cmd("tag","2","4294967296");assert(server.code==400);server.origin="http://evil.test";cmd("tag","2","8");assert(server.code==403);
 puts("PASS: actual sensing endpoints, peer matching, optional diagnostics, receiver/tag lease expiry, validation and four matching sketches");}
'''
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'motion.cpp';p.write_text(mock+header+'\n'+main)
    exe=Path(d)/'motion';subprocess.run(['g++','-std=c++11','-Wall','-Wextra',str(p),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
