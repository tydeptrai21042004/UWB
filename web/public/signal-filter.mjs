export const median=a=>{const s=[...a].sort((x,y)=>x-y),m=s.length>>1;return s.length%2?s[m]:(s[m-1]+s[m])/2;};
export const mad=a=>1.4826*median(a.map(x=>Math.abs(x-median(a))));
export function filterRange(state,value,at,profile='stable',noise=null,level=50){
 if(!Number.isFinite(value)||value<=0||!Number.isFinite(at))return null;
 const w=profile==='fast'?5:7,base=state&&at>state.at&&at-state.at<=4000?state:null;
 const history=base?.history||[],m=history.length?median(history):value,s=history.length?mad(history):0;
 const sigma=noise?.valid?noise.sigma:0;
 const threshold=noise?.valid?Math.max(.20,4*sigma,3*s):Math.max(.35,3*s),outlier=history.length>=3&&Math.abs(value-m)>threshold;
 // A second consistent jump is treated as motion rather than rejected forever.
 const persistent=outlier&&base?.candidate!==null&&Number.isFinite(base?.candidate)&&Math.abs(value-base.candidate)<=Math.max(.3,threshold*.5);
 const accepted=!outlier||persistent;const next=accepted?(persistent?[value]:[...history,value].slice(-w)):history;
 const innovation=Math.abs(value-(base?.filtered??value));
 const alpha=noise?.valid?(persistent||innovation>Math.max(.18,3*sigma)?(profile==='fast'?.8:.65):Math.max(.10,Math.min(profile==='fast'?.55:.35,.035/(.035+sigma)))):profile==='fast'?.65:innovation>.25?.45:.15;
 const strength=Number.isFinite(level)?Math.max(0,Math.min(100,level)):50;
 // 50 preserves the original adaptive filter. Keep confirmed motion responsive.
 const adjustedAlpha=strength<=50?alpha+(1-alpha)*(1-strength/50)*.85:alpha*(1-(persistent?.25:.75)*(strength-50)/50);
 const filtered=base?accepted?base.filtered+adjustedAlpha*(value-base.filtered):base.filtered:value;
 return {at,history:next,filtered,candidate:outlier&&!persistent?value:null,accepted,scale:Math.max(.15,Math.min(2,noise?.valid?Math.max(sigma,next.length>=3?mad(next):0):next.length>=3?mad(next):.45)),quality:accepted?1:.2};
}

// Measured point calibration: range offset only, never use a predicted position as truth.
export function measuredRangeBias(rows,anchors,point){
 if(!Array.isArray(rows)||rows.length!==3||!Array.isArray(anchors)||anchors.length!==3||!Array.isArray(point)||point.length!==2||!point.every(Number.isFinite))throw Error('Invalid measured reference');
 return rows.map((a,i)=>{if(!Array.isArray(a)||a.length<15||!a.every(x=>Number.isFinite(x)&&x>0&&x<=100))throw Error('Need 15 fresh ranges per anchor');const truth=Math.hypot(point[0]-anchors[i][0],point[1]-anchors[i][1]);if(truth<.3)throw Error('Reference must be at least 0.3 m from anchors');const bias=median(a)-truth,spread=mad(a);if(Math.abs(bias)>2||spread>.25)throw Error('Unstable or excessive range bias; verify geometry and LoS');return {bias,spread,n:a.length};});
}

// Per-session stationary range noise; not an absolute distance/bias calibration.
export const NOISE_DURATION_MS=30000;
export function stationaryNoise(rows){
 const a=Array.isArray(rows)?rows.filter(v=>Number.isFinite(v)&&v>0&&v<=100):[];
 if(a.length<5)return {valid:false,n:a.length,reason:'insufficient samples'};
 const center=median(a),mean=a.reduce((s,v)=>s+v,0)/a.length;
 const sd=Math.sqrt(a.reduce((s,v)=>s+(v-mean)**2,0)/(a.length-1));
 const robust=mad(a),half=Math.floor(a.length/2),drift=Math.abs(median(a.slice(0,half))-median(a.slice(-half)));
 const sigma=Math.max(.02,robust,sd*.5);
 const valid=sd<=.5&&drift<=Math.max(.10,Math.min(.20,3*robust))&&sigma<=.35;
 return {valid,n:a.length,median:center,mad:robust,sd,drift,sigma,reason:valid?'ok':'unstable stationary ranges'};
}
export function noiseCapture(){return {started:null,seen:[null,null,null],rows:[[],[],[]]};}
export function observeNoise(c,i,value,at,now){
 if(!Number.isInteger(i)||i<0||i>2||!Number.isFinite(value)||value<=0||value>100||!Number.isFinite(at)||at>now||now-at>1500)return;
 c.seen[i]=at;
 if(c.started===null&&c.seen.every(v=>v!==null&&now-v<=1500))c.started=now;
 if(c.started!==null&&at>=c.started&&at<c.started+NOISE_DURATION_MS)c.rows[i].push(value);
}
export function noiseRemaining(c,now){return c.started===null?null:Math.max(0,NOISE_DURATION_MS-(now-c.started));}
