import {get,put} from '@vercel/blob';
import {createHandler} from './cloud-handler.ts';
import weights from '../weights/active.json' with {type:'json'};
import example from '../geometry.example.json' with {type:'json'};
import type {Store,Geometry} from './cloud.ts';
const path=(id:number)=>`uwb/v1/device-${id}.json`;
const store:Store={async read(id){const b=await get(path(id),{access:'private',useCache:false});return b?.stream?await new Response(b.stream).json():null;},async write(d){await put(path(d.id),JSON.stringify(d),{access:'private',allowOverwrite:true,addRandomSuffix:false,contentType:'application/json'});}};
// Actual surveyed geometry is mandatory for cloud tracking; example is only for explicit diagnostic mode.
export async function dispatch(req:Request,route:string){try{const g=process.env.UWB_GEOMETRY_JSON?JSON.parse(process.env.UWB_GEOMETRY_JSON):process.env.UWB_ALLOW_SYNTHETIC==='1'?example:null;if(!g)return Response.json({error:'Set UWB_GEOMETRY_JSON to surveyed coordinates'},{status:503,headers:{'Cache-Control':'no-store'}});return await createHandler(store,weights,g as Geometry,process.env)(req,route);}catch{return Response.json({error:'Invalid cloud configuration'},{status:503,headers:{'Cache-Control':'no-store'}});}}
