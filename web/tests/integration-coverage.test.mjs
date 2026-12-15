import test from 'node:test';
import assert from 'node:assert/strict';
import {IDS,identify,synchronize,matches} from '../public/device-mode.mjs';
import {collectFresh} from '../public/stationary.mjs';
const modes=['active','passive','light','sensing','fixed'];
const health=(id,mode,tag)=>({id,mode,tag_id:tag,role:['active','fixed'].includes(mode)?id===tag?'tag':'anchor':'fixed'});
function fixture(initial,tag){
 const state=new Map(IDS.map(id=>[id,health(id,initial,tag)])),writes=[];
 const req=async(ip,path)=>{const id=+ip;if(path==='/health')return {...state.get(id)};writes.push([id,path]);if(path.startsWith('/mode?')){const q=new URL('http://mock'+path).searchParams;state.set(id,health(id,q.get('target'),+q.get('tag')));}return {ok:true};};
 return {state,writes,req,wait:async()=>{},boards:()=>IDS.map(id=>({ip:String(id),h:{...state.get(id)}}))};
}
for(const initial of modes)for(const target of modes)test(`mock transport: ${initial} -> ${target}, every selected Tag`,async()=>{
 for(const tag of IDS){const f=fixture(initial,4);const out=await synchronize(f.boards(),target,tag,f);assert(out.every(b=>matches(b.h,b.h.id,target,tag)));const writes=f.writes.length;await synchronize(out,target,tag,f);assert.equal(f.writes.length,writes);if(['active','fixed'].includes(target)&&tag!==4&&['active','fixed'].includes(initial)){const changes=f.writes.filter(x=>x[1].startsWith('/mode?'));assert.equal(changes[0][0],4);assert.equal(changes.at(-1)[0],tag);}}
});
test('offline board and duplicate identity block configuration',async()=>{const f=fixture('fixed',4);await assert.rejects(identify(IDS.map(String),{...f,req:async(ip,path)=>{if(+ip===2)throw Error('offline');return f.req(ip,path);}}),/offline/);await assert.rejects(identify(['0','0','2','4'],f),/Wrong device ID/);assert.equal(f.writes.length,0);});
test('unconfirmed reboot prevents starting tracking',async()=>{const f=fixture('fixed',4);await assert.rejects(synchronize(f.boards(),'active',0,{...f,rounds:1,polls:1,req:async(ip,path)=>+ip===4&&path.startsWith('/mode?')?{ok:true}:f.req(ip,path)}),/not confirmed/);});
test('stale, duplicate, malformed and pre-session observations cannot enter calibration',()=>{const rows={},seen={};for(const report of [{seq:0,age_ms:0},{seq:1.5,age_ms:0},{seq:1,age_ms:-1},{seq:1,age_ms:1501},{seq:1,age_ms:NaN},{seq:1,age_ms:101}])assert(!collectFresh(rows,seen,0,report,1100,1000));assert(collectFresh(rows,seen,0,{seq:1,age_ms:100},1100,1000));assert(!collectFresh(rows,seen,0,{seq:1,age_ms:0},1200,1000));assert.equal(rows[0].length,1);});
