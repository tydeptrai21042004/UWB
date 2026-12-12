import {replay} from '../lib/passive-api.mjs';
export default function(req,res){res.setHeader('Cache-Control','no-store');if(req.method!=='POST')return res.status(405).json({error:'POST required'});try{return res.status(200).json(replay(typeof req.body==='string'?JSON.parse(req.body):req.body));}catch(e){return res.status(400).json({error:e.message});}}
