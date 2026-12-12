// Optional BTDigg JSON adapter through the existing authenticated shared gateway.
import {boundedBTDiggRetryAfterMs} from "./btdigg-rock64.mjs";
const ORIGIN="https://magnetra-rock64.alexlab.media";
const MAX_BYTES=1_000_000;
const HEX=/^[a-f0-9]{40}$/i;
const SECRET=/^[A-Za-z0-9_-]{48,256}$/;

async function boundedJSON(response,max=MAX_BYTES){
 if(!/application\/json/i.test(response.headers.get("content-type")||"")||
    Number(response.headers.get("content-length")||0)>max||!response.body){
  await response.body?.cancel().catch(()=>{});
  throw Error("TorrentX invalid JSON response.");
 }
 const reader=response.body.getReader(), decoder=new TextDecoder("utf-8",{fatal:true});
 let bytes=0,body="";
 try{
  while(true){
   const {done,value}=await reader.read();
   if(done)break;
   bytes+=value.byteLength;
   if(bytes>max)throw Error("oversize");
   body+=decoder.decode(value,{stream:true});
  }
  body+=decoder.decode();
  return JSON.parse(body);
 }catch{throw Error("TorrentX invalid JSON response.");}
 finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}

function sizeText(n){
 if(!Number.isSafeInteger(n)||n<0)return null;
 if(n===0)return "0 B";
 const units=["B","KB","MB","GB","TB","PB"];
 const i=Math.min(units.length-1,Math.floor(Math.log(n)/Math.log(1000)));
 return (n/1000**i).toFixed(i===0?0:2).replace(/\.00$/,"")+" "+units[i];
}
function mapRows(data,q,category){
 if(data?.engine!=="TorrentX"||data.source!=="btdig"||data.query!==q||
    !Array.isArray(data.results)||data.count!==data.results.length||data.count>60||
    !["ok","empty_unverified"].includes(data.status)||
    (data.status==="ok")!==Boolean(data.count))
  throw Error("TorrentX invalid source response.");
 if(!data.count)throw Error("TorrentX empty response unverified.");
 const rows=[],seen=new Set();
 for(const r of data.results){
  if(r?.source!=="btdig"||typeof r.sourceId!=="string"||!HEX.test(r.sourceId)||
     typeof r.title!=="string"||!r.title.trim()||r.title.length>600||
     /[\x00-\x1f\x7f]/.test(r.title)||
     typeof r.magnetUri!=="string"||!r.magnetUri.startsWith("magnet:?")||r.magnetUri.length>12000)
   throw Error("TorrentX invalid source row.");
  const hash=r.sourceId.toLowerCase();
  const xt=new URLSearchParams(r.magnetUri.slice(8)).getAll("xt");
  if(xt.length!==1||xt[0].toLowerCase()!=="urn:btih:"+hash)
   throw Error("TorrentX source hash mismatch.");
  if(seen.has(hash))continue;
  seen.add(hash);
  rows.push({id:"btdigg:"+hash,provider:"btdigg",name:r.title.trim(),size:sizeText(r.sizeBytes),
   seeders:null,peers:null,date:typeof r.uploadedAt==="string"&&Number.isFinite(Date.parse(r.uploadedAt))?new Date(r.uploadedAt).toISOString():null,
   category,magnet:r.magnetUri,details:null,magnetSource:null,torrentFile:null,engine:"torrentx"});
 }
 return rows;
}

export function torrentxAvailable(env){
 return env?.MAGNETRA_TORRENTX_ENABLED==="1"&&typeof env.MAGNETRA_GATEWAY_TOKEN==="string"&&SECRET.test(env.MAGNETRA_GATEWAY_TOKEN);
}

export function rock64TorrentXSearcher(env,transport=fetch){
 if(env?.MAGNETRA_TORRENTX_ENABLED!=="1")return null;
 const secret=env?.MAGNETRA_GATEWAY_TOKEN;
 if(typeof secret!=="string"||!SECRET.test(secret))throw Error("TorrentX shared gateway is misconfigured.");
 return async (query,category="all")=>{
  const q=String(query).trim();
  if(q.length<2||q.length>180||/[\x00-\x1f\x7f]/.test(q))throw Error("Invalid TorrentX query.");
  const url=new URL("/v1/torrentx/search",ORIGIN);
  url.searchParams.set("q",q);
  let response;
  try{
   response=await transport(url.href,{method:"GET",redirect:"manual",signal:AbortSignal.timeout(22000),
    headers:{authorization:"Bearer "+secret,accept:"application/json"}});
  }catch(e){
   if(e?.name==="TimeoutError"||e?.name==="AbortError")throw Error("TorrentX gateway timeout.");
   throw Error("TorrentX gateway transport failed.");
  }
  if(response.status===429){
   const payload=await boundedJSON(response,2048);
   if(payload?.error==="LOCAL_COOLDOWN")throw Error("BTDigg Rock64 local pacing.");
   if(payload?.error!=="SOURCE_RATE_LIMIT")throw Error("TorrentX invalid rate-limit response.");
   const e=Error("BTDigg TorrentX HTTP 429.");
   e.retryAfterMs=boundedBTDiggRetryAfterMs(response.headers.get("retry-after"));
   throw e;
  }
  if(!response.ok){
   await response.body?.cancel().catch(()=>{});
   if(response.status===428)throw Error("TorrentX challenge requires human verification.");
   if(response.status>=300&&response.status<400)throw Error("TorrentX gateway redirect refused.");
   throw Error("TorrentX gateway HTTP "+response.status);
  }
  return mapRows(await boundedJSON(response),q,category);
 };
}
