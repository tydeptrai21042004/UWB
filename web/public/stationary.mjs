export const STATIONARY_MS=30000;
export const remaining=(start,now=Date.now())=>Math.max(0,STATIONARY_MS-(now-start));
export function collectFresh(rows,seen,link,report,now,start){
 if(!Number.isInteger(report?.seq)||report.seq<=0||!Number.isFinite(report.age_ms)||report.age_ms<0||report.age_ms>1500||now-report.age_ms<start||seen[link]>=report.seq)return false;
 seen[link]=report.seq;(rows[link]??=[]).push({...report,at:now-report.age_ms});return true;
}
