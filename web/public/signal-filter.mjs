export const median=a=>{const s=[...a].sort((x,y)=>x-y),m=s.length>>1;return s.length%2?s[m]:(s[m-1]+s[m])/2;};
export const mad=a=>1.4826*median(a.map(x=>Math.abs(x-median(a))));
export function filterRange(state,value,at,profile='stable'){
 if(!Number.isFinite(value)||value<=0||!Number.isFinite(at))return null;
 const w=profile==='fast'?5:7,base=state&&at>state.at&&at-state.at<=4000?state:null;
 const history=base?.history||[],m=history.length?median(history):value,s=history.length?mad(history):0;
 const threshold=Math.max(.35,3*s),outlier=history.length>=3&&Math.abs(value-m)>threshold;
 // A second consistent jump is treated as motion rather than rejected forever.
 const persistent=outlier&&base?.candidate!==null&&Number.isFinite(base?.candidate)&&Math.abs(value-base.candidate)<=Math.max(.3,threshold*.5);
 const accepted=!outlier||persistent;const next=accepted?(persistent?[value]:[...history,value].slice(-w)):history;
 const alpha=profile==='fast'?.65:Math.abs(value-(base?.filtered??value))>.25?.45:.15;
 const filtered=base?accepted?base.filtered+alpha*(value-base.filtered):base.filtered:value;
 return {at,history:next,filtered,candidate:outlier&&!persistent?value:null,accepted,scale:Math.max(.15,Math.min(2, next.length>=3?mad(next):.45)),quality:accepted?1:.2};
}

// Measured point calibration: range offset only, never use a predicted position as truth.
export function measuredRangeBias(rows,anchors,point){
 if(!Array.isArray(rows)||rows.length!==3||!Array.isArray(anchors)||anchors.length!==3||!Array.isArray(point)||point.length!==2||!point.every(Number.isFinite))throw Error('Invalid measured reference');
 return rows.map((a,i)=>{if(!Array.isArray(a)||a.length<15||!a.every(x=>Number.isFinite(x)&&x>0&&x<=100))throw Error('Need 15 fresh ranges per anchor');const truth=Math.hypot(point[0]-anchors[i][0],point[1]-anchors[i][1]);if(truth<.3)throw Error('Reference must be at least 0.3 m from anchors');const bias=median(a)-truth,spread=mad(a);if(Math.abs(bias)>2||spread>.25)throw Error('Unstable or excessive range bias; verify geometry and LoS');return {bias,spread,n:a.length};});
}
