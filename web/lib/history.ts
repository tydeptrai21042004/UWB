import {appendFileSync, mkdirSync, renameSync, statSync, readFileSync} from 'node:fs';
import {dirname} from 'node:path';

/** Single gateway writer; retain the current log and one previous segment. */
export function appendHistory(path: string, snapshot: Record<string, unknown>, maxBytes: number) {
  const {particles, trajectory, ...record} = snapshot;
  const line = JSON.stringify(record) + '\n';
  const bytes = Buffer.byteLength(line);
  if (bytes > maxBytes) throw Error('History record exceeds configured segment size');
  mkdirSync(dirname(path), {recursive: true});
  let size = 0;
  try { size = statSync(path).size; }
  catch (e) { if ((e as NodeJS.ErrnoException).code !== 'ENOENT') throw e; }
  if (size + bytes > maxBytes) renameSync(path, path + '.1');
  appendFileSync(path, line, 'utf8');
}

/** Read bounded recent records; skip torn final lines after an interrupted write. */
export function readHistory(path:string,maxBytes:number,limit:number){
 const rows:Record<string,unknown>[]=[];
 for(const file of [path+'.1',path]){
  try{if(statSync(file).size>maxBytes)continue;for(const line of readFileSync(file,'utf8').split('\n')){if(!line.trim())continue;try{const row=JSON.parse(line);if(row&&typeof row==='object')rows.push(row);}catch{}}}
  catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
 }
 return rows.slice(-limit);
}
