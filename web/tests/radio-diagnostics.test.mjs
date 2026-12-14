import test from 'node:test';import assert from 'node:assert/strict';
import {makeDiagnostics,delta,validCIR} from '../public/radio-diagnostics.mjs';
import {gridSolve,activeGrid,passiveClassical,residualDelay} from '../public/classical-position.mjs';
const ids=[0,1,2,4],ips=Object.fromEntries(ids.map(i=>[i,String(i)])),samples=Array(128).fill(10);
function mock({wrong=false,busy=false,viaBatch=false,stale=false}={}){let t=0,seq,tx,rx,scanning=busy;const calls=[];const d=makeDiagnostics(ips,{now:()=>t,wait:async n=>{t+=n;},sequence:()=>100,request:async(ip,path)=>{const id=+ip;calls.push([id,path]);let data;if(path==='/health')data={id,tag_id:4,mode:wrong&&id===1?'active':'passive',role:wrong&&id===1?'anchor':'fixed'};else if(path==='/scan?run=0'){if(!busy)scanning=false;data={ok:true};}else if(path.startsWith('/pulse')){[seq,rx]=path.split('=')[1].split('%2C').map(Number);tx=id;data={ok:true};}else if(path==='/batch')data={id,boot:1,scanning,tx_done:0,rx_frames:0,tx_timeout:0,cir_fail:0,reports:viaBatch&&id===rx?[{tx,seq:stale?seq-1:seq,age_ms:20,samples}]:[]};else if(path.startsWith('/cir')&&!viaBatch)data={samples};else throw Object.assign(Error('HTTP 404'),{status:404});return {data,ms:1};}});return {d,calls};}
test('direct requires correct mode and will not transmit on mismatch',async()=>{const {d,calls}=mock({wrong:true});await assert.rejects(d.direct({paths:[[0,1]],attempts:1}),/Passive/);assert.ok(!calls.some(x=>x[1].startsWith('/pulse')));});
test('direct checks actual stopped scan before transmitting',async()=>{const {d,calls}=mock({busy:true});await assert.rejects(d.direct({paths:[[0,1]],attempts:1}),/scheduler/);assert.ok(!calls.some(x=>x[1].startsWith('/pulse')));});
test('direct tests matching CIR and unique sequences',async()=>{const {d}=mock();const r=await d.direct({paths:[[0,1]],attempts:2});assert.equal(r.rows.filter(x=>x.ok).length,2);assert.notEqual(r.rows[0].seq,r.rows[1].seq);});
test('batch recovery is sequence-specific, stale reports rejected',async()=>{let r=await mock({viaBatch:true}).d.direct({paths:[[0,1]],attempts:1});assert.equal(r.rows[0].via,'batch');r=await mock({viaBatch:true,stale:true}).d.direct({paths:[[0,1]],attempts:1});assert.equal(r.rows[0].ok,false);});
test('counter deltas reject reboot and invalid CIR',()=>{assert.equal(delta({boot:1},{boot:2}),null);assert.equal(delta({boot:1,rx_frames:4},{boot:1,rx_frames:9}).rx_frames,5);assert.equal(validCIR(Array(128).fill(0)),false);});
test('raw robust grid works without CNN, no position with missing anchor',()=>{const a=[[0,0],[3,0],[3,3]],p=[1.1,1.4],body={anchors:a,bounds:[[0,3],[0,3]],links:a.map((v,i)=>({anchor:i,range_m:Math.hypot(v[0]-p[0],v[1]-p[1])}))};let r=activeGrid(body);assert.ok(Math.hypot(r.position[0]-p[0],r.position[1]-p[1])<.02);assert.equal(r.uncertainty_m,null);assert.equal(activeGrid({...body,links:body.links.slice(0,2)}).position,null);});
test('single-CIR residual does not invent data and rejects unchanged background',()=>{const g={anchors:[[0,0],[3,0],[3,3],[0,3]],bounds_xy:[[0,3],[0,3]]},mean=Array(128).fill(10),v=Array(128).fill(0);assert.equal(residualDelay(mean,mean,v,g,0),null);const cur=mean.slice();cur[3]=cur[4]=30;assert.ok(residualDelay(cur,mean,v,g,0));const r=passiveClassical({geometry:g,links:[{pair:0,profiles:[cur,mean,null,v]}]},'residual');assert.equal(r.position,null);});

import {assessNode,schedulerEligible,summarizeDirect,rangeStats} from '../public/radio-health.mjs';
test('TX timeout is separate from connectivity and zero CIR failures is not a pass',()=>{
 assert.equal(assessNode({tx_done:0,tx_timeout:161,rx_frames:0,cir_fail:0}).code,'tx-failed');
 assert.equal(assessNode({tx_done:0,tx_timeout:0,rx_frames:0,cir_fail:0}).code,'idle');
 assert.equal(assessNode(null).code,'unknown');
});
test('guided baseline skips scheduler when radio counters do not confirm transmission',async()=>{
 const {d,calls}=mock();const r=await d.guided({attempts:1,allowScheduler:true});assert.equal(r.skipped,true);assert.equal(r.baseline.rows.length,12);assert.ok(!calls.some(x=>x[1]==='/scan?run=1'));assert.ok(r.baseline.rows.every(x=>x.tx_delta!==null));
});
test('scheduler eligibility requires successful transmission and CIR from each node',()=>{
 const result={deltas:Object.fromEntries(ids.map(id=>[id,{tx_done:1,tx_timeout:0}])),rows:ids.map(tx=>({tx,ok:true}))};assert.equal(schedulerEligible(result,ids),true);result.deltas[0].tx_timeout=1;assert.equal(schedulerEligible(result,ids),false);
});
test('range stats use median and MAD; untested directions do not look like failures',()=>{
 assert.equal(rangeStats([1,1,1,99]).median,1);assert.equal(rangeStats([]).n,0);assert.equal(rangeStats([1]).sd,null);const x=summarizeDirect([{tx:0,rx:1,ack:true,ok:false}],[[0,1],[1,0]]);assert.equal(x[0].accepted,1);assert.equal(x[0].valid,0);assert.equal(x[1].attempts,0);
});
test('robust grid rejects inconsistent ranging instead of showing a false position',()=>{const a=[[0,0],[3,0],[3,3]],body={anchors:a,bounds:[[0,3],[0,3]],links:a.map((v,i)=>({anchor:i,range_m:80}))};assert.equal(activeGrid(body).position,null);});
test('residual grid requires three genuine reflected observations, no fabricated variance',()=>{const g={anchors:[[0,0],[3,0],[3,3],[0,3]],bounds_xy:[[0,3],[0,3]]},mean=Array(128).fill(10),v=Array(128).fill(0);const r=passiveClassical({geometry:g,links:[{pair:0,profiles:[mean,mean,null,v]}]},'residual-grid');assert.equal(r.position,null);assert.equal(r.estimator,'residual-grid-experimental');});

import {newPacer,pacingProfile,permitted,paceResult} from '../public/radio-pacing.mjs';
test('stable pacing enforces global quiet period and round rest',()=>{const p=newPacer();assert.equal(paceResult(p,0,1,{ok:true},1000),700);assert.equal(permitted(p,2,4,1699),false);assert.equal(permitted(p,2,4,1700),true);assert.equal(paceResult(p,0,1,{ok:true,round:true},1700),1500);assert.equal(permitted(p,2,4,3199),false);});
test('node-wide TX cooldown affects other outgoing links, not unrelated nodes',()=>{const p=newPacer('fast');paceResult(p,2,0,{ok:false,txFailed:true},0);paceResult(p,2,1,{ok:false,txFailed:true},700);assert.equal(permitted(p,2,4,1500),false);assert.equal(permitted(p,0,4,1500),true);assert.equal(permitted(p,2,4,2700),true);assert.equal(pacingProfile('safe').rest,2000);});
test('pacing benchmark uses six delays and returns evidence for every block',async()=>{const {d}=mock();const r=await d.pacing({paths:[[0,1]],attempts:1,reverse:true});assert.deepEqual(r.blocks.map(b=>b.settle),[3000,2000,1500,700,300,180]);assert.ok(r.blocks.every(b=>b.rows.length===1));});
test('unrelated wrong-mode node does not block a selected compatible pair',async()=>{const {d}=mock({wrong:true});const r=await d.direct({paths:[[0,2]],attempts:1});assert.equal(r.rows.length,1);assert.equal(r.rows[0].ok,true);});
test('all-path direct skips unavailable directions instead of counting false failures',async()=>{const {d}=mock({wrong:true});const r=await d.direct({attempts:1});assert.equal(r.rows.length,6);assert.equal(r.skipped.length,6);});

import {directionPlan,storedDirections} from '../public/radio-pacing.mjs';
import {measuredRangeBias} from '../public/signal-filter.mjs';
test('direction selection locks six distinct pairs and requires measured reverse evidence',()=>{
 const rows=Array.from({length:5},()=>({tx:4,rx:0,ok:true,tx_delta:{tx_done:1,tx_timeout:0}}));
 let p=directionPlan(rows);assert.equal(p.length,6);assert.equal(p.find(x=>x.k===2).tx,4);assert.equal(new Set(p.map(x=>x.k)).size,6);assert.deepEqual(p.map(x=>x.tx),p.map(x=>x.tx).sort((a,b)=>a-b));assert.equal(directionPlan(rows.slice(0,2)).find(x=>x.k===2).tx,0);
 const store={getItem:()=>JSON.stringify({at:100,ips,rows})};assert.equal(storedDirections(ids.map(i=>'http://'+i),store,200).find(x=>x.k===2).tx,4);assert.equal(storedDirections(ids.map(i=>'http://'+i),store,3600200).find(x=>x.k===2).tx,0);
});
test('turnaround comparison separates both fixed directions and alternating, with guards',async()=>{const {d}=mock();const r=await d.turnaround({paths:[[0,1]],attempts:3});assert.deepEqual(r.blocks.map(b=>b.rows.length),[3,3,6]);assert.deepEqual(r.blocks[2].rows.map(x=>x.tx),[0,1,0,1,0,1]);assert.equal(d.report.events.filter(e=>e.kind==='turnaround').length,5);});
test('grouped diagnostic reduces role switches without losing a pair',async()=>{const {d}=mock();const r=await d.direct({attempts:1,grouped:true});assert.equal(r.rows.length,12);assert.deepEqual(r.rows.map(x=>x.tx),[0,0,0,1,1,1,2,2,2,4,4,4]);assert.equal(d.report.events.filter(e=>e.kind==='turnaround').length,3);});
test('measured active bias removes constant offset without changing raw data',()=>{const a=[[0,0],[3,0],[0,3]],point=[1,1],z=[.15,-.1,.3],rows=a.map((p,i)=>Array(15).fill(Math.hypot(p[0]-1,p[1]-1)+z[i]));const b=measuredRangeBias(rows,a,point);b.forEach((v,i)=>assert.ok(Math.abs(v.bias-z[i])<1e-9));assert.equal(rows[0].length,15);assert.throws(()=>measuredRangeBias(rows.map(x=>x.slice(0,10)),a,point),/15/);assert.throws(()=>measuredRangeBias(rows.map(x=>x.map((v,i)=>v+i*.2)),a,point),/Unstable/);});
