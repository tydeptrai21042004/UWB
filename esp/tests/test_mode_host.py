"""Host compile actual firmware mode storage/slot mapping with mocked NVS and HTTP.
No Arduino or physical-radio claim."""
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def test_all_modes_and_tag_slots():
    # Reuse the existing mock String/WebServer definitions without executing its suite.
    existing=(ROOT/'tests/test_motion_sensing_host.py').read_text()
    mock=existing.split("mock=r'''",1)[1].split("'''",1)[0]
    mock=mock.split('bool permit()',1)[0].replace('bool sensingBoot=true;','')
    mock += r'''
using WebServer=Server;
struct PrefState{uint8_t cfg=68;bool present=false,fail=false;} nv;
struct Preferences{bool begin(const char*,bool){return !nv.fail;} uint8_t getUChar(const char* key,uint8_t fallback){assert(std::string(key)=="config6");return nv.present?nv.cfg:fallback;} size_t putUChar(const char* key,uint8_t x){assert(std::string(key)=="config6");nv.cfg=x;nv.present=true;return 1;}void end(){}};
struct {int restarts=0;void restart(){restarts++;}} ESP;
'''
    # String concatenation in real endpoint is String-led; mock supplies Arduino APIs.
    source=(ROOT/'anchor0/dual_mode.cpp').read_text().replace('#include "dual_mode.h"','')
    for name in ['anchor1','anchor2','tag']:
        assert (ROOT/name/'dual_mode.cpp').read_bytes()==(ROOT/'anchor0/dual_mode.cpp').read_bytes()
    main=r'''
int main(){
 const uint8_t ids[]={0,1,2,4}, flags[]={0,8,16,32,64};
 assert(readActiveMode()&&fixedBoot&&selectedTag==4);
 for(auto flag:flags)for(auto tag:ids){nv.present=true;nv.cfg=flag|tag;readActiveMode();assert(selectedTag==tag);assert(fixedBoot==(flag==64));assert(lightBoot==(flag==32));assert(sensingBoot==(flag==16));assert(activeBoot==(flag==8||flag==16||flag==64));int slot=0;for(auto id:ids){assert(anchorSlot(id)==(id==tag?-1:slot));if(id!=tag)slot++;}assert(anchorSlot(3)==-1);}
 nv.cfg=67;readActiveMode();assert(fixedBoot&&selectedTag==4);nv.cfg=8|16|1;readActiveMode();assert(fixedBoot&&selectedTag==4);nv.cfg=128|2;readActiveMode();assert(fixedBoot&&selectedTag==4);
 registerModeEndpoint(server,"fixed",0);auto call=[&](const char* target,const char* tag){server.m=HTTP_POST;server.args={{"target",target},{"tag",tag}};server.routes["/mode"]();};
 call("invalid","4");assert(server.code==400);call("fixed","3");assert(server.code==400);
 server.auth="0";call("active","1");assert(server.code==403);server.auth="1";
 call("fixed","4");assert(server.code==200&&!pending);
 nv.fail=true;call("active","1");assert(server.code==500&&!pending);nv.fail=false;
 call("active","1");assert(server.code==200&&pending&&nv.cfg==9);call("passive","4");assert(server.code==409);
 assert(serviceModeRestart()&&ESP.restarts==0);now+=500;assert(serviceModeRestart()&&ESP.restarts==1);
}
'''
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'mode.cpp';p.write_text(mock+source+main);exe=Path(d)/'mode'
        subprocess.run(['g++','-std=c++11','-Wall','-Wextra',str(p),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
