import {handle,info} from '../lib/active-api.mjs';
export default function(req,res){res.setHeader('Cache-Control','no-store');try{if(req.method==='GET')return res.status(200).json(info());if(req.method!=='POST')return res.status(405).end();return res.status(200).json(handle(typeof req.body==='string'?JSON.parse(req.body):req.body));}catch(e){return res.status(400).json({error:e.message});}}
