import test from "node:test";
import assert from "node:assert/strict";
import {rock64TorrentXSearcher} from "../src/torrentx-rock64.mjs";
import worker from "../src/index.mjs";
const secret="x".repeat(64),env={MAGNETRA_TORRENTX_ENABLED:"1",MAGNETRA_GATEWAY_TOKEN:secret};
const hash="0123456789abcdef0123456789abcdef01234567";
const q="Ubuntu 24.04";
const record={source:"btdig",sourceId:hash,title:"Ubuntu 24.04",magnetUri:"magnet:?xt=urn:btih:"+hash,sizeBytes:2000000000,seeders:0,seedersUnknown:true};
const payload=(rows=[record])=>({engine:"TorrentX",source:"btdig",query:q,count:rows.length,status:rows.length?"ok":"empty_unverified",results:rows});
const reply=(data,status=200,headers={})=>new Response(JSON.stringify(data),{status,headers:{"content-type":"application/json",...headers}});
test("feature gate is off by default and requires server credential",()=>{
 assert.equal(rock64TorrentXSearcher({}),null);
 assert.throws(()=>rock64TorrentXSearcher({MAGNETRA_TORRENTX_ENABLED:"1"}),/misconfigured/);
});
test("one fixed authenticated JSON request and unknown seeders stay null",async()=>{
 let calls=0;
 const find=rock64TorrentXSearcher(env,async(url,options)=>{
  calls++;
  assert.equal(new URL(url).origin,"https://magnetra-rock64.alexlab.media");
  assert.equal(new URL(url).pathname,"/v1/torrentx/search");
  assert.equal(new URL(url).searchParams.get("q"),q);
  assert.equal(options.headers.authorization,"Bearer "+secret);
  assert.equal(options.redirect,"manual");
  return reply(payload([record,record]));
 });
 const rows=await find(q);
 assert.equal(calls,1);assert.equal(rows.length,1);assert.equal(rows[0].provider,"btdigg");
 assert.equal(rows[0].seeders,null);assert.equal(rows[0].peers,null);assert.equal(rows[0].engine,"torrentx");
 assert.equal(rows[0].magnet,record.magnetUri);
});
test("local pacing and upstream 429 are distinct and never retried",async()=>{
 for(const error of ["LOCAL_COOLDOWN","SOURCE_RATE_LIMIT"]){
  let calls=0;
  const find=rock64TorrentXSearcher(env,async()=>{calls++;return reply({error},429,{"retry-after":"120"});});
  await assert.rejects(find(q),e=>error==="LOCAL_COOLDOWN"?/local pacing/.test(e.message):/HTTP 429/.test(e.message)&&e.retryAfterMs===120000);
  assert.equal(calls,1);
 }
});
test("reject malformed attribution, wrong hash, empty, challenge and redirects",async()=>{
 for(const response of [
  reply({...payload(),query:"other"}),
  reply(payload([{...record,source:"other"}])),
  reply(payload([{...record,magnetUri:"magnet:?xt=urn:btih:"+"a".repeat(40)}])),
  reply(payload([])),new Response("",{status:428}),new Response("",{status:302,headers:{location:"https://other.invalid"}})
 ]){
  let calls=0;
  const find=rock64TorrentXSearcher(env,async()=>{calls++;return response;});
  await assert.rejects(find(q));
  assert.equal(calls,1);
 }
});
test("real Worker route keeps BTDigg ID and marks candidate health without old backend",async()=>{
 const original=globalThis.fetch;
 let calls=0;
 globalThis.fetch=async(url)=>{
  calls++;assert.equal(new URL(url).pathname,"/v1/torrentx/search");
  return reply(payload());
 };
 try{
  const health=await worker.fetch(new Request("https://index.alexlab.media/api/health"),env);
  assert.equal((await health.json()).btdiggEngine,"torrentx-candidate");
  const response=await worker.fetch(new Request("https://index.alexlab.media/api/search?providers=btdigg&q=Ubuntu%2024.04"),env);
  const d=await response.json();
  assert.equal(response.status,200);assert.equal(d.errors.length,0);assert.equal(d.total,1);
  assert.equal(d.results[0].provider,"btdigg");assert.equal(d.results[0].engine,"torrentx");assert.equal(calls,1);
 }finally{globalThis.fetch=original;}
});

test("dedicated candidate route fails closed if disabled or wrong provider",async()=>{
 const original=globalThis.fetch;
 globalThis.fetch=async()=>{throw Error("UNEXPECTED_SOURCE_CALL");};
 try{
  const path="https://index.alexlab.media/api/torrentx/search?q=Ubuntu&providers=";
  const disabled=await worker.fetch(new Request(path+"btdigg"),{});
  assert.equal(disabled.status,503);
  const wrong=await worker.fetch(new Request(path+"torrent9"),env);
  assert.equal(wrong.status,400);
  const baseline=await worker.fetch(new Request("https://index.alexlab.media/api/providers"),{});
  assert.equal((await baseline.json()).btdiggEngine,undefined);
  const active=await worker.fetch(new Request("https://index.alexlab.media/api/providers"),env);
  const data=await active.json();
  assert.equal(data.btdiggEngine,"torrentx-candidate");
  assert.equal(data.providers.length,46);
 }finally{globalThis.fetch=original;}
});
test("dedicated candidate path accepts genuine JSON fixture and has no legacy fallback",async()=>{
 const original=globalThis.fetch;
 let calls=0;
 globalThis.fetch=async(url)=>{
  calls++;assert.equal(new URL(url).pathname,"/v1/torrentx/search");
  const query=new URL(url).searchParams.get("q");
  return reply({...payload(),query,results:[{...record,title:query}]});
 };
 try{
  const url="https://index.alexlab.media/api/torrentx/search?q=Ubuntu%2024.04%20LTS&providers=btdigg";
  const response=await worker.fetch(new Request(url),env);
  const data=await response.json();
  assert.equal(data.errors.length,0);
  assert.equal(data.results[0]?.engine,"torrentx");
  assert.equal(calls,1);
 }finally{globalThis.fetch=original;}
});
