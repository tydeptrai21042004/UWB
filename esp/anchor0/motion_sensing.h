#pragma once
// Included by active.cpp after the WebServer and permit() declarations.
struct MotionReading {uint32_t seq, at; float range, rx, fp, quality;};
static MotionReading motionRows[32];
static uint8_t motionCount=0, motionPeer=255;
static uint32_t motionToken=0, motionUntil=0, motionSeq=0;
static bool motionArmed=false, motionInitiator=false;
static void motionStop(){DW1000Ranging.stopSensingPeer();motionArmed=false;}
void sensingCaptureRange(const byte* address,float d,float rx,float fp,float q){
    if(!sensingBoot||!motionArmed||motionInitiator||address[0]!=motionPeer+1||address[1]!=0xA5)return;
    if((int32_t)(millis()-motionUntil)>=0||!isfinite(d)||d<=0||d>100)return;
    if(motionCount>=32)return;
    motionRows[motionCount++]={++motionSeq,millis(),d,
        isfinite(rx)&&rx>=-150&&rx<=20?rx:NAN,
        isfinite(fp)&&fp>=-150&&fp<=20?fp:NAN,
        isfinite(q)&&q>0&&q<=100000?q:NAN};
}
static bool motionPost(){
    String origin=server.header("Origin");
    if(origin!=WEB_ORIGIN&&origin!="http://localhost:8000"&&origin!="http://127.0.0.1:8000"){server.send(403);return false;}
    server.sendHeader("Access-Control-Allow-Origin",origin);server.sendHeader("Vary","Origin");
    server.sendHeader("Access-Control-Allow-Methods","POST, OPTIONS");server.sendHeader("Access-Control-Allow-Headers","X-UWB-Request, Content-Type");server.sendHeader("Access-Control-Allow-Private-Network","true");server.sendHeader("Cache-Control","no-store");
    if(server.method()==HTTP_OPTIONS){server.send(204);return false;}
    if(server.method()!=HTTP_POST||server.header("X-UWB-Request")!="1"){server.send(403);return false;}return true;
}
static String motionNumber(float v, unsigned decimals){return isfinite(v)?String(v,decimals):String("null");}
static void registerSensingEndpoints(){
    server.on("/sense-role",HTTP_ANY,[]{
        if(!motionPost())return;
        String role=server.arg("role");
        if(role=="stop"){motionStop();server.send(200,"application/json","{\"ok\":true}");return;}
        String p=server.arg("peer"),t=server.arg("token");
        if((role!="tag"&&role!="anchor")||(p!="0"&&p!="1"&&p!="2"&&p!="4")||p.toInt()==NODE_ID||t.length()<1||t.length()>10){server.send(400);return;}
        for(unsigned i=0;i<t.length();i++)if(t[i]<'0'||t[i]>'9'){server.send(400);return;}
        uint64_t raw=strtoull(t.c_str(),nullptr,10);if(raw==0||raw>0xFFFFFFFFULL){server.send(400);return;}
        // Do not accept a new role over an outstanding initiator lease.
        if(motionArmed&&motionInitiator&&(int32_t)(millis()-motionUntil)<0){server.send(409);return;}
        motionStop();motionPeer=(uint8_t)p.toInt();motionToken=(uint32_t)raw;motionCount=0;
        motionInitiator=role=="tag";motionUntil=millis()+(motionInitiator?2200:6000);
        DW1000Ranging.setSensingPeer(motionInitiator,motionPeer);motionArmed=true;
        server.send(200,"application/json",String("{\"ok\":true,\"token\":")+motionToken+"}");
    });
    server.on("/sense-status",HTTP_ANY,[]{
        if(!permit())return;
        uint32_t v[5];DW1000Ranging.sensingCounters(v);
        String s=String("{\"id\":")+NODE_ID+",\"boot\":"+bootId+",\"token\":"+motionToken+",\"peer\":"+motionPeer+",\"armed\":"+(motionArmed?"true":"false")+",\"initiator\":"+(motionInitiator?"true":"false")+",\"rows\":"+motionCount+",\"poll_attempts\":"+v[0]+",\"rx_callbacks\":"+v[1]+",\"poll_rx\":"+v[2]+",\"range_rx\":"+v[3]+",\"rejected\":"+v[4]+"}";
        server.send(200,"application/json",s);
    });
    server.on("/sense-read",HTTP_ANY,[]{
        if(!permit())return;
        if(server.arg("token")!=String(motionToken)||motionInitiator||motionToken==0){server.send(404);return;}
        String s=String("{\"id\":")+NODE_ID+",\"peer\":"+motionPeer+",\"token\":"+motionToken+",\"boot\":"+bootId+",\"rows\":[";s.reserve(4500);
        for(unsigned i=0;i<motionCount;i++){const auto& r=motionRows[i];if(i)s+=',';s+=String("{\"seq\":")+r.seq+",\"age_ms\":"+(millis()-r.at)+",\"range_m\":"+String(r.range,4)+",\"rx_dbm\":"+motionNumber(r.rx,3)+",\"fp_dbm\":"+motionNumber(r.fp,3)+",\"quality\":"+motionNumber(r.quality,4)+"}";}
        s+="]}";server.send(200,"application/json",s);
    });
}
static void sensingLoop(){
    if(motionArmed&&(int32_t)(millis()-motionUntil)>=0)motionStop();
    if(motionArmed){DW1000.pollSensingInterrupt();DW1000Ranging.loop();}
    server.handleClient();
    if(motionArmed&&(int32_t)(millis()-motionUntil)>=0)motionStop();
    if(motionArmed){DW1000.pollSensingInterrupt();DW1000Ranging.loop();}
    else delay(1);
}
