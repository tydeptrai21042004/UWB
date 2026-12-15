import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {filterRange} from '../public/signal-filter.mjs';
import {MotionGate} from '../public/fixed-motion-core.mjs';
import '../public/noise-control.js';
const {smoothPoint,adjustedScore,thresholdFactor}=globalThis.uwbNoise;
const read=f=>readFileSync(new URL('../public/'+f,import.meta.url),'utf8');
test('Active range smoothing increases monotonically and default remains unchanged',()=>{
 const state={at:1000,history:[3,3,3],filtered:3,candidate:null};
 const values=[0,50,100].map(level=>filterRange(state,3.15,1100,'stable',null,level).filtered);
 assert(values[0]>values[1]&&values[1]>values[2]);
 assert.equal(values[1],filterRange(state,3.15,1100,'stable').filtered);
 assert.equal(filterRange(state,3.15,6000,'stable',null,100).filtered,3.15);
 const reject=filterRange(state,5,1100,'stable',null,100);assert.equal(reject.accepted,false);
 assert.equal(filterRange(reject,5,1200,'stable',null,100).accepted,true);
});
test('Passive smoothing never bridges missing or stale data, and level 0 is identity',()=>{
 assert.deepEqual(smoothPoint([1,1],[2,2],0,100),[2,2]);
 assert.equal(smoothPoint([1,1],null,100,100),null);
 assert.deepEqual(smoothPoint(null,[2,2],100,100),[2,2]);
 assert.deepEqual(smoothPoint([1,1],[2,2],100,6000),[2,2]);
 assert(smoothPoint([1,1],[1.1,1.1],100,100)[0]<smoothPoint([1,1],[1.1,1.1],50,100)[0]);
});
test('Modes 3–5 stronger noise suppression lowers evidence, preserving default and clear motion',()=>{
 assert.equal(thresholdFactor(50),1);assert(adjustedScore(2,0)>2);assert(adjustedScore(2,100)<2);
 for(const [level,motion] of [[0,true],[50,true],[100,false]]){const gate=new MotionGate(),links=[{score:adjustedScore(2.1,level)}];gate.update(links);assert.equal(gate.update(links),motion);}
 const gate=new MotionGate();const strong=[{score:adjustedScore(6,100)}];gate.update(strong);assert(gate.update(strong));
});
test('All five pages expose an accessible slider and the correct mode-specific default',()=>{
 for(const [i,name] of ['active','index','light','motion','fixed-motion'].entries()){
  const html=read(name+'.html');assert.match(html,/noise-control\.js/);assert.match(html,/label for="noise-level"/);assert.match(html,new RegExp(`id="noise-level" data-mode="${i+1}" type="range" min="0" max="100" step="1" value="${i===1?0:50}"`));
 }
});
test('Slider updates the live setting and persists independently by mode',()=>{
 let listener,events=[],stored=new Map([['uwb-noise-level-v1-5','74']]);
 const slider={defaultValue:'50',dataset:{mode:'5'},setAttribute(){},addEventListener(_,fn){listener=fn;}};const output={};
 const ctx={document:{getElementById:id=>id==='noise-level'?slider:output},localStorage:{getItem:k=>stored.get(k)??null,setItem:(k,v)=>stored.set(k,v)},Event:class{constructor(type){this.type=type;}},dispatchEvent:e=>events.push(e.type)};
 vm.runInNewContext(read('noise-control.js'),ctx);assert.equal(ctx.uwbNoise.level,74);assert.equal(output.textContent,'74%');slider.value='90';listener();assert.equal(ctx.uwbNoise.level,90);assert.equal(stored.get('uwb-noise-level-v1-5'),'90');assert.deepEqual(events,['uwb-noise-change']);
});
test('Live processing paths are wired and Mode 5 learning persists raw scores',()=>{
 assert.match(read('active.js'),/filterRange\([^;]+uwbNoise\?\.level/);assert.match(read('app.js'),/uwbNoise\?\.smoothPoint/);assert.match(read('motion.js'),/uwbNoise\?\.adjustedScore/);assert.match(read('fixed-motion.js'),/rawScore:v\.score/);assert.match(read('fixed-motion.js'),/learn\.samples\.push[^;]+l\.rawScore/);
});
