import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, appendFileSync, readFileSync, rmSync, statSync, existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {appendHistory, readHistory} from '../lib/history.ts';

test('temporary JSONL history rotates, retains recent frames and omits large arrays',()=>{
  const tmp=mkdtempSync(join(tmpdir(),'uwb-history-'));
  try {
    const path=join(tmp,'runtime','history.jsonl'), limit=1024;
    for(let i=0;i<100;i++)appendHistory(path,{updated:i,position:[2,3],links:[{id:'0-4',range_m:2.1}],trajectory:[[0,0]],particles:[[1,2]]},limit);
    const rows=[path+'.1',path].flatMap(p=>{assert.ok(statSync(p).size<=limit);return readFileSync(p,'utf8').trim().split('\n').map(s=>JSON.parse(s));});
    assert.equal(rows.at(-1).updated,99);assert.ok(rows[0].updated>0);
    assert.ok(rows.every((r,i)=>!('particles' in r)&&!('trajectory' in r)&&(!i||r.updated===rows[i-1].updated+1)));
    appendHistory(path,{updated:100,position:[3,4]},limit);
    assert.ok(readFileSync(path,'utf8').includes('"updated":100'));
    assert.throws(()=>appendHistory(path,{huge:'x'.repeat(2000)},limit),/exceeds/);
    assert.ok(!existsSync(path+'.2'));
  }finally{rmSync(tmp,{recursive:true,force:true});}
});

test('history reader respects bounds, limits and torn final lines',()=>{
 const dir=mkdtempSync(join(tmpdir(),'uwb-read-')),path=join(dir,'history.jsonl');
 try{for(let i=0;i<100;i++)appendHistory(path,{updated:i},1024);assert.deepEqual(readHistory(path,1024,2).map(x=>x.updated),[98,99]);assert.deepEqual(readHistory(path,1,2),[]);appendFileSync(path,'{"incomplete":');assert.equal(readHistory(path,1024,1)[0].updated,99);}finally{rmSync(dir,{recursive:true,force:true});}
});
