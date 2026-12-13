// Evidence from one uninterrupted test, never a physical-hardware certification.
export function assessNode(d){
 if(!d||!['tx_done','tx_timeout','rx_frames','cir_fail'].every(k=>Number.isFinite(d[k])&&d[k]>=0))return {code:'unknown',label:'Không đủ bộ đếm / thiết bị restart'};
 if(d.tx_timeout>0&&d.tx_done===0)return {code:'tx-failed',label:'TX timeout, chưa hoàn thành TX'};
 if(d.tx_timeout>0)return {code:'unstable',label:'TX gián đoạn'};
 if(d.tx_done>0&&d.rx_frames>0)return {code:'observed',label:'Có TX và RX trong lần thử'};
 if(d.tx_done>0)return {code:'tx-only',label:'Có TX, chưa thấy RX'};
 if(d.rx_frames>0)return {code:'rx-only',label:'Có RX, chưa thấy TX'};
 return {code:'idle',label:'Chưa thấy hoạt động radio'};
}
export function summarizeDirect(rows,paths){return paths.map(([tx,rx])=>{const a=rows.filter(r=>r.tx===tx&&r.rx===rx);return {tx,rx,attempts:a.length,accepted:a.filter(r=>r.ack).length,valid:a.filter(r=>r.ok).length,batch:a.filter(r=>r.via==='batch').length};});}
export function schedulerEligible(result,ids){return ids.every(id=>{const d=result.deltas?.[id];return d&&d.tx_done>0&&d.tx_timeout===0&&result.rows.some(r=>r.tx===id&&r.ok);});}
export function rangeStats(v){const a=v.filter(Number.isFinite).sort((x,y)=>x-y),n=a.length;if(!n)return {n};const median=x=>x.length%2?x[x.length>>1]:(x[x.length/2-1]+x[x.length/2])/2;const m=median(a),mean=a.reduce((s,x)=>s+x,0)/n;return {n,median:m,mad:median(a.map(x=>Math.abs(x-m)).sort((x,y)=>x-y)),mean,sd:n>1?Math.sqrt(a.reduce((s,x)=>s+(x-mean)**2,0)/(n-1)):null,min:a[0],max:a[n-1]};}
