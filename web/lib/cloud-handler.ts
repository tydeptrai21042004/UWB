import {timingSafeEqual} from 'node:crypto';
import {Model,IDS} from './engine.ts';
import {feedback} from './protocol.ts';
import {validateDevice,validateGeometry,reconstruct,TTL,type Store,type Geometry} from './cloud.ts';
const equal=(a:string,b:string)=>{const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y);};
const auth=(req:Request,secret:string|undefined)=>!!secret&&secret.length>=24&&equal(req.headers.get('authorization')||'','Bearer '+secret);
const headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'};
const json=(x:any,status=200)=>Response.json(x,{status,headers});
export function createHandler(store:Store,weights:any,g:Geometry,env:Record<string,string|undefined>){
 const model=new Model(weights);validateGeometry(g);const modelInfo={format:model.sourceFormat,provenance:model.meta.provenance,bytes:Buffer.byteLength(JSON.stringify(weights)),supported_links:model.supportedLinks,method:'U-FusePF active scalar-range adaptation',transport:'cloud-https'};
 return async function handle(req:Request,route:string){try{
  const now=Date.now()/1000;
  if(route==='device'){
   if(req.method!=='POST')return json({error:'POST required'},405);
   // Authenticate device ID in header before parsing body or performing storage I/O.
   const id=Number(req.headers.get('x-uwb-id'));if(!IDS.includes(id)||req.headers.get('x-uwb-id')!==String(id)||!auth(req,env['UWB_DEVICE_TOKEN_'+id]))return json({error:'Unauthorized'},401);
   const n=Number(req.headers.get('content-length')||0);if(n>16000)return json({error:'Payload too large'},413);
   // Bound request stream even for chunked requests.
   const reader=req.body?.getReader();if(!reader)return json({error:'Missing payload'},400);let size=0;const chunks:Uint8Array[]=[];for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>16000){await reader.cancel();return json({error:'Payload too large'},413);}chunks.push(value);}
   let device;try{device=validateDevice(JSON.parse(Buffer.concat(chunks).toString('utf8')),now);if(device.id!==id)throw Error('ID mismatch');}catch{return json({error:'Invalid device payload'},400);}
   await store.write(device);
   const {state}=reconstruct(model,g,await Promise.all(IDS.map(i=>i===id?Promise.resolve(device):store.read(i))),Date.now()/1000,env.UWB_ALLOW_SYNTHETIC==='1');
   return new Response(feedback(state,1,Date.now()>>>0,Date.now()/1000,TTL),{headers:{...headers,'Content-Type':'text/plain'}});
  }
  if(req.method!=='GET')return json({error:'GET required'},405);
  if(!auth(req,env.UWB_VIEW_TOKEN))return json({error:'Unauthorized'},401);
  if(route==='model')return json(modelInfo);
  const {state,history}=reconstruct(model,g,await Promise.all(IDS.map(i=>store.read(i))),Date.now()/1000,env.UWB_ALLOW_SYNTHETIC==='1');
  if(route==='state')return json(state);
  if(route==='health')return json({nodes:state.nodes,oled_feedback:state.oled_feedback,diagnostics:state.diagnostics,transport:'cloud-https'});
  if(route==='history'){const n=Number(new URL(req.url).searchParams.get('limit')??600);return Number.isInteger(n)&&n>=1&&n<=2000?json(history.slice(-n)):json({error:'Invalid limit'},400);}
  return json({error:'Not found'},404);
 }catch(e){console.error('Cloud request failed:',e instanceof Error?e.name:'unknown');return json({error:'Cloud storage or configuration unavailable'},503);}};
}
