import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

// Execute the actual deployed frontend in a deterministic fake browser. The
// transport and UI are mocked; acquisition, timing and calibration are real code.
function fixture(){
  let now=100000, captured, requests=[], handler, writes=[], removals=[];
  const elements=new Map(), element=()=>({append(){},addEventListener(){},style:{},dataset:{},setAttribute(){},textContent:''});
  const doc={getElementById(id){if(!elements.has(id))elements.set(id,element());return elements.get(id);},createElement:element};
  const ctx=vm.createContext({document:doc,crypto:{getRandomValues:a=>(a[0]=9,a)},Date:{now:()=>now},console:{warn(){}},AbortController,ResizeObserver:class{observe(){}},setInterval(){},confirm:()=>true,localStorage:{setItem(...a){writes.push(a)},removeItem(...a){removals.push(a)},getItem(){return null}},capture:s=>captured=s,advance:ms=>{now+=ms},transport:async(...args)=>{requests.push(args);return handler(...args);}});
  const run=code=>vm.runInContext(code,ctx);
  const source=readFileSync(new URL('../public/app.js',import.meta.url),'utf8');
  run(source.replace(/controls\(\);render\(\{\.\.\.base\(\),status:'idle'\}\);void refreshModel\(\);\s*$/,''));
  run(`render=s=>capture(s); node=(...args)=>transport(...args); api=async()=>{throw Error('Unexpected inference');};
    geometry={anchors:[],bounds_xy:[]};config={ips:ids.map(String),controller:new AbortController(),online:ids.slice(),checked:true,healthAt:Date.now()}; modelInfo={ready:true};`);
  // Replace the real timer implementation through the sandbox setTimeout global.
  ctx.setTimeout=(resolve,ms)=>{now+=ms;resolve();};
  const samples=Array(128).fill(5);
  const ok=(_c,i,path)=>path==='/health'?{id:[0,1,2,4][i],mode:'passive',tag_id:4,role:'fixed'}:path.startsWith('/cir')?{samples}:path==='/batch'?{scanning:false}:{ok:true};
  handler=ok;
  return {run,requests,ok,samples,writes,removals,setHandler:f=>handler=f,step:()=>run('cycle(config)'),advance:ms=>{now+=ms},snapshot:()=>captured};
}
const notFound=()=>Object.assign(Error('not ready'),{httpStatus:404});
test('poll retries 404 using identical sequence and sends only one pulse',async()=>{
  const f=fixture();let reads=0;
  f.setHandler((...a)=>{if(a[2].startsWith('/cir')&&++reads===1)throw notFound();return f.ok(...a);});
  const r=await f.run('acquire(config,0,()=>true)');assert.equal(r.samples.length,128);
  assert.equal(f.requests.length,3);assert.equal(f.requests[1][2],f.requests[2][2]);
  assert.match(f.requests[0][2],/cmd=10%2C1/);assert.match(f.requests[1][2],/seq=10&tx=0/);
});
test('invalid CIR and pulse errors are distinct and no invalid samples accepted',async()=>{
  const f=fixture();f.setHandler((...a)=>a[2].startsWith('/cir')?{samples:Array(128).fill(0)}:f.ok(...a));
  assert.equal((await f.run('acquire(config,0,()=>true)')).error,'CIR: invalid samples');
  f.setHandler(()=>{throw Object.assign(Error('bad request'),{httpStatus:400});});
  assert.equal((await f.run('acquire(config,0,()=>true)')).error,'Pulse: HTTP 400');
});
test('radio validation independent of calibration and health checks throttled',async()=>{
  const f=fixture();for(let i=0;i<3;i++)await f.step();
  assert.equal(f.run('radioSnapshot().filter(r=>r.recent===3).length'),6);assert.equal(f.run('Object.keys(bg).length'),0);
  assert.equal(f.requests.filter(a=>a[2]==='/health').length,0);
  f.advance(5001);await f.step();assert.equal(f.requests.filter(a=>a[2]==='/health').length,4);
});
test('isolated misses retain four valid samples and completed links are skipped',async()=>{
  const f=fixture();f.run('cal=pairs.map(()=>[]);calUntil=Date.now()+CAL_WINDOW_MS;');
  for(let i=0;i<4;i++)await f.step();assert.equal(f.run('cal[0].length'),4);
  f.setHandler((...a)=>{if(a[2].startsWith('/cir')&&a[1]===1)throw notFound();return f.ok(...a);});
  await f.step();assert.equal(f.run('cal[0].length'),4);assert.equal(f.run('rings[0].length'),0);assert.equal(f.run('Object.keys(bg).length'),5);
  f.setHandler(f.ok);const before=f.requests.length;await f.step();
  assert.equal(f.requests.slice(before).filter(a=>a[2].startsWith('/pulse')).length,1);assert.equal(f.run('Object.keys(bg).length'),6);assert.equal(f.run('cal'),null);assert.equal(f.run('rings.every(r=>r.length===0)'),true);
});
test('timeout preserves completed links and clears fresh inference rings',async()=>{
  const f=fixture();f.run('cal=pairs.map(()=>[]);calUntil=Date.now()+CAL_WINDOW_MS;bg[0]=stats([Array(128).fill(5)]);rings[0]=[Array(128).fill(5)];');
  f.advance(60001);assert.equal(f.run('expireCalibration()'),true);assert.equal(f.run('cal'),null);assert.equal(f.run('Object.keys(bg).length'),1);assert.equal(f.run('rings.every(r=>!r.length)'),true);assert.match(f.run('calNotice'),/60 s: 1\/6/);
});
test('three calibrated links permit inference only after eight fresh samples',async()=>{
  const f=fixture();f.run('for(let k of [0,1,3])bg[k]=stats([Array(128).fill(5)]);finishCalibration("partial");let calls=0;api=async body=>{calls++;return {status:"insufficient",links:[],position:null};};');
  for(let i=0;i<7;i++)await f.step();assert.equal(f.run('calls'),0);await f.step();assert.equal(f.run('calls'),1);
});

test('delayed CIR beyond old 350ms budget is retrieved with matching sequence',async()=>{
  const f=fixture();let reads=0;
  f.setHandler((...a)=>{if(a[2].startsWith('/cir')&&++reads<5)throw notFound();return f.ok(...a);});
  const r=await f.run('acquire(config,0,()=>true)');assert.equal(r.samples.length,128);
  assert.equal(f.requests.filter(a=>a[2].startsWith('/pulse')).length,1);
  assert.equal(new Set(f.requests.slice(1).map(a=>a[2])).size,1);
});
test('occupied-room reference uses five genuine samples, is marked experimental and never persisted',async()=>{
  const f=fixture();f.run('startCalibration("occupied")');assert.equal(f.run('referenceMode'),'occupied');
  for(let i=0;i<5;i++)await f.step();assert.equal(f.run('Object.keys(bg).length'),6);assert.notEqual(f.run('cal'),null);f.advance(30000);await f.step();assert.equal(f.run('cal'),null);
  assert.equal(f.run('base().reference_mode'),'occupied');assert.equal(f.writes.length,0);assert.equal(f.removals.length,0);
});
test('empty-room reference persists only after all six links collect five samples',async()=>{
  const f=fixture();f.run('startCalibration("empty")');for(let i=0;i<4;i++)await f.step();assert.equal(f.writes.length,0);
  await f.step();assert.equal(f.writes.length,0);assert.notEqual(f.run('cal'),null);f.advance(30000);await f.step();assert.equal(f.writes.length,1);assert.equal(f.run('Object.keys(bg).length'),6);
});
test('all 404 responses cannot fabricate calibration or inference',async()=>{
  const f=fixture();f.run('startCalibration("occupied")');f.setHandler((...a)=>{if(a[2].startsWith('/cir'))throw notFound();return f.ok(...a);});
  for(let i=0;i<20&&f.run('cal!==null');i++)await f.step();
  assert.equal(f.run('cal'),null);assert.equal(f.run('Object.keys(bg).length'),0);assert.equal(f.writes.length,0);
  assert.match(f.run('calNotice'),/0\/6 links calibrated/);
});
test('coordinator batch deduplicates frames, retains ring after misses, and counts scheduled slots',async()=>{
  const f=fixture();let seq=120,report=true;
  f.run('config.scheduler=true;config.tag=4; resetBatch();');
  f.setHandler((_c,i,path)=>{if(path==='/scan?run=1')return {ok:true};if(path==='/batch')return {id:[0,1,2,4][i],boot:123+i,scan_seq:i===0?seq:0,scanning:i===0,reports:i===1&&report?[{tx:0,seq:120,age_ms:0,samples:f.samples}]:[]};return f.ok(_c,i,path);});
  await f.step();seq=121;await f.step();assert.equal(f.run('rings[0].length'),1);assert.equal(f.run('directedStats[0].successes'),1);
  await f.step();assert.equal(f.run('rings[0].length'),1);report=false;seq=133;await f.step();assert.equal(f.run('rings[0].length'),1);assert.equal(f.run('directedStats[0].attempts'),2);
  f.advance(16000);await f.step();assert.equal(f.run('rings[0].length'),0);assert.equal(f.run('Object.keys(pendingFrames).length'),0);
});
test('reverse directions never enter calibrated forward ring',async()=>{
  const f=fixture();let seq=120;
  f.run('config.scheduler=true;config.tag=4;resetBatch();');
  f.setHandler((_c,i,path)=>path==='/scan?run=1'?{ok:true}:path==='/batch'?{id:[0,1,2,4][i],boot:10+i,scan_seq:i===0?seq:0,scanning:i===0,reports:i===0&&seq>126?[{tx:1,seq:126,age_ms:0,samples:f.samples}]:[]}:f.ok(_c,i,path));
  await f.step();seq=127;await f.step();assert.equal(f.run('directedStats[6].successes'),1);assert.equal(f.run('rings.every(r=>!r.length)'),true);
});

test('zero scheduled CIR triggers explicit scan stop before direct pulse',async()=>{
  const f=fixture();f.run('config.scheduler=true;config.tag=4;resetBatch();');
  let scanning=false;f.setHandler((_c,i,path)=>{if(path.startsWith('/scan?')){scanning=path.endsWith('1');return {ok:true};}return path==='/batch'?{id:[0,1,2,4][i],boot:10+i,scan_seq:i===0?120:0,scanning:i===0&&scanning,reports:[]}:f.ok(_c,i,path);});
  await f.step();f.advance(20100);await f.step();assert.equal(f.run('config.direct'),true);
  const paths=f.requests.map(a=>a[2]);assert.ok(paths.indexOf('/scan?run=0')<paths.findIndex(p=>p.startsWith('/pulse')));assert.equal(f.run('radio[0].successes'),1);
});
test('direct fallback calibrates only genuine forward CIR and preserves minimum ring size',async()=>{
  const f=fixture();f.run('config.scheduler=true;config.tag=4;cal=pairs.map(()=>[]);calUntil=Date.now()+CAL_WINDOW_MS;referenceMode="empty";');
  await f.run('enableDirect(config,()=>true,"test")');for(let i=0;i<30;i++)await f.step();assert.equal(f.run('Object.keys(bg).length'),6);f.advance(30000);await f.step();assert.equal(f.run('cal'),null);assert.equal(f.run('rings.every(r=>r.length===0)'),true);
});
test('failed scan stop prevents direct radio transmission',async()=>{
  const f=fixture();f.setHandler((_c,i,path)=>{if(path==='/scan?run=0')throw Error('timeout');return f.ok(_c,i,path);});
  await assert.rejects(f.run('enableDirect(config,()=>true,"test")'),/timeout/);assert.equal(f.run('Boolean(config.direct)'),false);assert.equal(f.requests.some(a=>a[2].startsWith('/pulse')),false);
});

test('wrong mode is reported separately and no pulse or calibration starts',async()=>{const f=fixture();f.run('config.scheduler=true;config.tag=4;config.checked=false;');f.setHandler((_c,i,path)=>path==='/health'?{id:[0,1,2,4][i],mode:'active',tag_id:4,role:i===3?'tag':'anchor'}:f.ok(_c,i,path));await f.step();assert.equal(f.run('config.health.filter(h=>h.status==="wrong mode").length'),4);assert.equal(f.run('config.online.length'),0);f.run('startCalibration("empty")');assert.equal(f.run('cal'),null);assert.equal(f.requests.some(a=>a[2].startsWith('/pulse')||a[2].startsWith('/scan')),false);});
test('health failures pause calibration rather than attempting nonexistent links',async()=>{const f=fixture();f.run('config.scheduler=true;config.tag=4;config.checked=false;config.health=ids.map(id=>({id,mode:"passive",tag_id:4,role:"fixed",status:"ready",failures:0}));cal=pairs.map(()=>[]);calUntil=Date.now()+CAL_WINDOW_MS;');f.setHandler(()=>{throw Error('timeout');});await f.step();assert.equal(f.run('config.health.every(h=>h.status==="retrying")'),true);assert.equal(f.run('calPausedAt>0'),true);assert.equal(f.requests.some(a=>a[2].startsWith('/pulse')),false);f.advance(5001);await f.step();f.advance(5001);await f.step();assert.equal(f.run('config.health.every(h=>h.status==="disconnected")'),true);});
test('stable baseline trims extreme samples without altering genuine source profiles',()=>{const f=fixture();assert.equal(f.run('backgroundStats([...Array.from({length:19},()=>Array(128).fill(5)),Array(128).fill(900)])[0][0]'),5);});

test('sparse real CIR permits calibration but not fresh inference',async()=>{const f=fixture();f.run('config.scheduler=true;config.tag=4;config.health=ids.map(id=>({id,status:"ready"})); for(const k of [0,1,3])acceptFrame(k,Array(128).fill(5),Date.now());');f.advance(10000);assert.equal(f.run('readyRadio(config)'),true);assert.equal(f.run('radioSnapshot().filter(r=>r.recent>=3).length'),0);assert.equal(f.run('Object.keys(bg).length'),0);f.advance(36000);assert.equal(f.run('readyRadio(config)'),false);});
test('direct 404s return to scheduler and never manufacture samples',async()=>{const f=fixture();f.run('config.scheduler=true;config.tag=4;config.directTried=true;');await f.run('enableDirect(config,()=>true,"test")');f.setHandler((...a)=>{if(a[2].startsWith('/cir'))throw notFound();return f.ok(...a);});for(let i=0;i<6;i++)await f.step();f.advance(18001);await f.step();assert.equal(f.run('config.direct'),false);assert.equal(f.run('config.directTried'),true);assert.equal(f.run('radio.every(r=>r.successes===0)'),true);assert.equal(f.run('Object.keys(bg).length'),0);});
test('intermittent scheduler does not switch after a recent genuine CIR',async()=>{const f=fixture();f.run('config.scheduler=true;config.tag=4;config.scanTrialAt=Date.now()-30000;acceptFrame(0,Array(128).fill(5),Date.now()-4000);');f.setHandler((_c,i,path)=>path==='/batch'?{id:[0,1,2,4][i],boot:10+i,scan_seq:i===0?120:0,scanning:i===0,reports:[]}:f.ok(_c,i,path));await f.step();assert.equal(f.run('Boolean(config.direct)'),false);});

test('live direct recovers exact CIR from batch, rejects unrelated sequence',async()=>{const f=fixture();f.run('config.scheduler=true;');let q;f.setHandler((_c,i,path)=>{if(path.startsWith('/pulse')){q=Number(path.split('=')[1].split('%2C')[0]);return {ok:true};}if(path.startsWith('/cir'))throw notFound();if(path==='/batch')return {id:1,reports:[{tx:0,seq:q,age_ms:50,samples:f.samples}]};return f.ok(_c,i,path);});const r=await f.run('acquire(config,0,()=>true)');assert.equal(r.samples.length,128);assert.equal(r.age_ms,50);});
test('direct cooldown skips repeated bad link without manufacturing samples',async()=>{const f=fixture();f.run('config.scheduler=true;');await f.run('enableDirect(config,()=>true,"test")');f.setHandler((...a)=>{if(a[2].startsWith('/cir'))throw notFound();return f.ok(...a);});for(let i=0;i<3;i++){f.run('config.directIndex=0');await f.run('directCycle(config,()=>true)');}const before=f.requests.length;f.run('config.directIndex=0');await f.run('directCycle(config,()=>true)');assert.equal(f.requests.length,before);assert.equal(f.run('radio[0].successes'),0);});
test('scheduler stops on measured TX timeout streak and will not restart automatically',async()=>{const f=fixture();let timeouts=0,scanning=false;f.run('config.scheduler=true;config.tag=4;');f.setHandler((_c,i,path)=>{if(path.startsWith('/scan?')){scanning=path.endsWith('1');return {ok:true};}if(path==='/batch')return {id:[0,1,2,4][i],boot:12+i,scan_seq:120+timeouts,scanning:i===0&&scanning,tx_done:0,tx_timeout:i===0?timeouts:0,reports:[]};return f.ok(_c,i,path);});await f.step();timeouts=11;await f.step();assert.equal(f.run('config.radioBlocked'),true);assert.equal(scanning,false);const before=f.requests.filter(a=>a[2]==='/scan?run=1').length;await f.step();assert.equal(f.requests.filter(a=>a[2]==='/scan?run=1').length,before);});
