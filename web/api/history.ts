import {dispatch} from '../lib/cloud-vercel.ts';
export default {fetch(req:Request){return dispatch(req,'history');}};
