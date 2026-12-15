/* Shared browser-only noise adjustment. Keep measured inputs and calibration unchanged. */
(function(root){
  const clamp=(v,fallback=50)=>typeof v==='number'&&Number.isFinite(v)?Math.max(0,Math.min(100,v)):fallback;
  const thresholdFactor=v=>{const n=clamp(v);return n<=50?.65+.35*n/50:1+.7*(n-50)/50;};
  const adjustedScore=(score,v)=>score/thresholdFactor(v);
  const point=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
  function smoothPoint(previous,current,level,age,maxAge=5000){
    if(!point(current))return null;
    const amount=clamp(level,0)/100;
    if(!amount||!point(previous)||!Number.isFinite(age)||age<0||age>maxAge)return current;
    // Large changes pass faster; smoothing never fills in missing observations.
    const d=Math.hypot(current[0]-previous[0],current[1]-previous[1]);
    const alpha=1-.85*amount/(1+d/.6);
    return current.map((x,i)=>previous[i]+alpha*(x-previous[i]));
  }
  let level=50;
  function init(){
    const slider=root.document?.getElementById('noise-level');if(!slider)return;
    const output=root.document.getElementById('noise-value'), key='uwb-noise-level-v1-'+slider.dataset.mode;
    const initial=Number(slider.defaultValue);level=initial;
    try{const stored=root.localStorage.getItem(key);if(stored!==null&&stored.trim()!=='')level=clamp(Number(stored),initial);}catch{}
    const update=()=>{slider.value=String(level);output.textContent=level+'%';slider.setAttribute('aria-valuetext',level+' phần trăm');};update();
    slider.addEventListener('input',()=>{level=clamp(Number(slider.value),initial);update();try{root.localStorage.setItem(key,String(level));}catch{}root.dispatchEvent(new Event('uwb-noise-change'));});
  }
  root.uwbNoise={get level(){return level;},thresholdFactor,adjustedScore,smoothPoint};
  if(root.document)init(); // deferred script, after the HTML has been parsed
})(globalThis);
