// Search-only TorrentX adapter. Node 22, no downloads or automatic retry.
import http from "node:http";
import {timingSafeEqual,randomBytes} from "node:crypto";
import {readFileSync,openSync,writeFileSync,fsyncSync,closeSync,renameSync,unlinkSync} from "node:fs";
import {dirname,join} from "node:path";
import {homedir} from "node:os";
import {pathToFileURL} from "node:url";

const GAP=30_000,UNCERTAIN=30*60_000,MAX_BYTES=3_000_000;
function saveState(path,data){
 const temp=path+"."+randomBytes(8).toString("hex");
 let fd;
 try{
  fd=openSync(temp,"wx",0o600);
  writeFileSync(fd,JSON.stringify(data));fsyncSync(fd);closeSync(fd);fd=undefined;
  renameSync(temp,path);
  const dir=openSync(dirname(path),"r");
  try{fsyncSync(dir);}finally{closeSync(dir);}
 }finally{
  if(fd!==undefined)closeSync(fd);
  try{unlinkSync(temp);}catch(e){if(e.code!=="ENOENT")throw e;}
 }
}
export function durableGate(path,clock=Date.now){
 let state;
 try{
  state=JSON.parse(readFileSync(path,"utf8"));
  if(!Number.isSafeInteger(state?.until)||state.until<0||typeof state.inFlight!=="boolean")throw Error("Invalid cooldown state.");
 }catch(e){
  if(e.code!=="ENOENT")throw e;
  state={until:0,inFlight:false};
 }
 let failed=false;
 function set(until,inFlight){
  const next={until,inFlight};
  try{saveState(path,next);state=next;}
  catch{failed=true;throw Error("Cooldown persistence failed.");}
 }
 set(Math.max(state.until,clock()+(state.inFlight?UNCERTAIN:GAP)),false);
 return {
  ready:()=>!failed,
  remaining:()=>Math.max(0,Math.ceil((state.until-clock())/1000)),
  begin(){if(failed||state.inFlight||state.until>clock())return false;set(clock()+GAP,true);return true;},
  extend(until){if(!Number.isSafeInteger(until))throw Error("Invalid cooldown.");set(Math.max(state.until,until),true);},
  finish(){set(state.until,false);}
 };
}
function retryMs(value,now){
 if(typeof value!=="string"||!value.trim())return 60_000;
 const raw=value.trim();
 const delay=/^\d+$/.test(raw)?Number(raw)*1000:Date.parse(raw)-now;
 if(!Number.isSafeInteger(delay)||delay<0||delay>Number.MAX_SAFE_INTEGER-now)return 30*24*60*60_000;
 return Math.max(60_000,delay);
}
function send(res,status,data,headers={}){
 if(res.destroyed||res.writableEnded)return;
 res.writeHead(status,{"content-type":"application/json","cache-control":"no-store",...headers});
 res.end(JSON.stringify(data));
}
export function createTorrentxServer({Adapter,token,statePath,transport=fetch,clock=Date.now}){
 if(typeof token!=="string"||!(/^[A-Za-z0-9_-]{64}$/).test(token))throw Error("Invalid API credential.");
 const expected=Buffer.from("Bearer "+token),gate=durableGate(statePath,clock);
 let busy=false;
 const server=http.createServer(async(req,res)=>{
  let url;
  try{url=new URL(req.url,"http://127.0.0.1");}catch{return send(res,400,{error:"INVALID_REQUEST"});}
  if(req.method!=="GET")return send(res,405,{error:"METHOD"});
  if(!req.url.startsWith("/")||url.origin!=="http://127.0.0.1"||req.url.length>2500||
     Number(req.headers["content-length"]||0)>0||req.headers["transfer-encoding"])
   return send(res,400,{error:"INVALID_REQUEST"});
  if(url.pathname==="/health"&&!url.search)return send(res,gate.ready()?200:503,{ok:gate.ready(),engine:"TorrentX",version:"0.4.6",source:"btdig",busy});
  if(url.pathname!=="/api/search")return send(res,404,{error:"NOT_FOUND"});
  const given=Buffer.from(req.headers.authorization||"");
  if(given.length!==expected.length||!timingSafeEqual(given,expected))return send(res,401,{error:"UNAUTHORIZED"});
  const q=url.searchParams.get("q")||"";
  if([...url.searchParams.keys()].length!==1||q!==q.trim()||q.length<2||q.length>180||/[\x00-\x1f\x7f]/.test(q))
   return send(res,400,{error:"INVALID_QUERY"});
  if(!gate.ready())return send(res,503,{error:"COOLDOWN_STATE_UNAVAILABLE"});
  if(busy||gate.remaining()>0)return send(res,429,{error:"LOCAL_COOLDOWN"},{"Retry-After":String(Math.max(1,gate.remaining()))});
  try{if(!gate.begin())return send(res,429,{error:"LOCAL_COOLDOWN"},{"Retry-After":String(Math.max(1,gate.remaining()))});}
  catch{return send(res,503,{error:"COOLDOWN_STATE_UNAVAILABLE"});}
  busy=true;
  let requests=0,html="",status=502,payload={error:"SOURCE_ERROR"},headers={};
  try{
   const adapter=new Adapter({
    async text(address,signal){
     if(++requests!==1)throw Error("REQUEST_LIMIT");
     const target=new URL(address);
     if(target.origin!=="https://btdig.com"||target.pathname!=="/search"||
        target.username||target.password||target.hash||target.searchParams.get("q")!==q||
        [...target.searchParams.keys()].length!==1)throw Error("INVALID_ORIGIN");
     const response=await transport(target.href,{method:"GET",redirect:"manual",signal:AbortSignal.any([signal,AbortSignal.timeout(12000)])});
     if(response.status===429){
      gate.extend(clock()+retryMs(response.headers.get("retry-after"),clock()));
      status=429;payload={error:"SOURCE_RATE_LIMIT"};headers={"Retry-After":String(gate.remaining())};
      await response.body?.cancel().catch(()=>{});throw Error("SOURCE_RATE_LIMIT");
     }
     if(response.status!==200){
      status=response.status===403?403:response.status===504?504:502;
      await response.body?.cancel().catch(()=>{});throw Error("UPSTREAM_HTTP");
     }
     if(!response.body||!/text\/html/i.test(response.headers.get("content-type")||"")||
        Number(response.headers.get("content-length")||0)>MAX_BYTES){
      await response.body?.cancel().catch(()=>{});throw Error("INVALID_SOURCE_RESPONSE");
     }
     let bytes=0;const chunks=[];
     for await(const chunk of response.body){
      bytes+=chunk.byteLength;
      if(bytes>MAX_BYTES)throw Error("RESPONSE_TOO_LARGE");
      chunks.push(chunk);
     }
     html=Buffer.concat(chunks).toString("utf8");
     return html;
    }
   });
   const results=await adapter.search({intent:{query:q},limit:30,signal:AbortSignal.timeout(18000)});
   if(!Array.isArray(results)||results.length>60)throw Error("INVALID_RESULTS");
   if(!results.length&&/too many requests/i.test(html)){
    gate.extend(clock()+60_000);status=503;payload={error:"VISIBLE_REFUSAL"};
   }else if(!results.length&&/captcha|verify you are human|one more step/i.test(html)){
    gate.extend(clock()+60_000);status=428;payload={error:"VERIFICATION_REQUIRED"};
   }else{
    const rows=[...new Map(results.map(r=>[r.sourceId||r.id,r])).values()];
    status=200;payload={engine:"TorrentX",source:"btdig",query:q,status:rows.length?"ok":"empty_unverified",count:rows.length,results:rows};
   }
  }catch(e){
   if(e?.name==="TimeoutError"||e?.name==="AbortError"){status=504;payload={error:"SOURCE_TIMEOUT"};}
  }finally{
   try{gate.finish();}catch{status=503;payload={error:"COOLDOWN_STATE_UNAVAILABLE"};headers={};}
   busy=false;
  }
  send(res,status,payload,headers);
 });
 server.requestTimeout=5000;server.headersTimeout=5000;server.keepAliveTimeout=1000;server.maxConnections=16;
 return server;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const token=readFileSync(join(process.env.CREDENTIALS_DIRECTORY,"api-token"),"utf8").trim();
 const {BtdigAdapter}=await import(pathToFileURL(join(homedir(),"magnetra-torrentx/dist/index.js")).href);
 const server=createTorrentxServer({Adapter:BtdigAdapter,token,statePath:join(process.env.STATE_DIRECTORY,"cooldown.json")});
 server.listen(9696,"127.0.0.1",()=>console.log("MAGNETRA TORRENTX DURABLE API READY"));
}
