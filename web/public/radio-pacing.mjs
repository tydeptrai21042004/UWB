// Browser-side pacing only. No change to DW1000 PHY or scheduler slot timing.
export const PACING={fast:{rest:180,fail:700,round:300,health:5000,reads:[60,150,250],maxAge:2500},stable:{rest:700,fail:1500,round:1500,health:15000,reads:[100,200,300],maxAge:8000},safe:{rest:2000,fail:5000,round:3000,health:20000,reads:[100,300],maxAge:12000}};
export function pacingProfile(name){return PACING[name]??PACING.stable;}
export function newPacer(name='stable'){return {name,until:0,links:{},nodes:{},lastRest:0};}
export function permitted(p,tx,rx,now){return now>=Math.max(p.until,p.nodes['tx'+tx]?.until??0,p.nodes['rx'+rx]?.until??0,p.links[tx+','+rx]?.until??0);}
export function paceResult(p,tx,rx,{ok,txFailed=false,rxMiss=false,round=false},now){const cfg=pacingProfile(p.name),key=tx+','+rx;const l=p.links[key]??{fails:0};l.fails=ok?0:l.fails+1;l.until=now+(l.fails>=3?Math.min(15000,5000*2**(l.fails-3)):0);p.links[key]=l;
 for(const [key,bad,good] of [['tx'+tx,txFailed,ok],['rx'+rx,rxMiss,ok]]){const n=p.nodes[key]??{fails:0,until:0};if(good){n.fails=0;n.until=0;}else if(bad){n.fails++;if(n.fails>=2)n.until=now+Math.min(15000,2000*2**(n.fails-2));}p.nodes[key]=n;}
 p.lastRest=Math.max(ok?cfg.rest:Math.min(15000,cfg.fail*2**Math.min(3,l.fails-1)),round?cfg.round:0);p.until=now+p.lastRest;return p.lastRest;
}
