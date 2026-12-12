import {readFileSync,existsSync} from 'node:fs';
import {Model} from './lib/engine.ts';
new Model(JSON.parse(readFileSync(new URL('./weights/active.json',import.meta.url),'utf8')));
for(const f of ['index.html','demo.json','app.js','style.css']) if(!existsSync(new URL('./public/'+f,import.meta.url))) throw Error('Missing '+f);
console.log('Legacy static output validated: public/');
