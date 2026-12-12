import test from 'node:test';import assert from 'node:assert/strict';import {handle,info} from '../lib/active-api.mjs';import {loadActive,predictActive} from '../lib/active-cnn.mjs';
const anchors=[[0,0],[6,0],[6,4]],bounds=[[0,6],[0,4]],p=[2,1],links=anchors.map((a,i)=>({anchor:i,range_m:Math.hypot(a[0]-p[0],a[1]-p[1])}));
test('active raw PF uses three direct ranges',()=>{let out=handle({mode:'raw',anchors,bounds,links});assert.equal(out.status,'normal');assert.ok(out.position.every(Number.isFinite));assert.ok(out.uncertainty_m>=0);assert.equal(out.links.length,3);});
test('active insufficient observations do not fabricate a position',()=>{assert.equal(handle({mode:'raw',anchors,bounds,links:links.slice(0,2)}).position,null);});
test('reject duplicate anchors and collinear geometry',()=>{assert.throws(()=>handle({mode:'raw',anchors,bounds,links:[links[0],links[0]]}));assert.throws(()=>handle({mode:'raw',anchors:[[0,0],[1,1],[2,2]],bounds,links}));});
test('missing/synthetic active CNN not automatically replaced with raw model',()=>{if(!info().ready)assert.throws(()=>handle({mode:'cnn',anchors,bounds,links}));});
