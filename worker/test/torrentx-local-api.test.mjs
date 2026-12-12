import test from "node:test";
import assert from "node:assert/strict";
import {mkdtempSync,rmSync,writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {durableGate,createTorrentxServer} from "../../rock64/torrentx-api.mjs";
test("persistent deadline survives restart; interrupted request conservatively pauses",()=>{
 const dir=mkdtempSync(join(tmpdir(),"torrentx-fixture-")),file=join(dir,"state.json");
 let now=100000;
 try{
  const gate=durableGate(file,()=>now);
  assert.equal(gate.remaining(),30);
  now+=31000;assert.equal(gate.begin(),true);
  gate.extend(now+120000);gate.finish();
  now+=1000;
  const restored=durableGate(file,()=>now);assert.equal(restored.remaining(),119);
  now+=120000;assert.equal(restored.begin(),true);
  const interrupted=durableGate(file,()=>now);assert.equal(interrupted.remaining(),1800);
  writeFileSync(file,"broken");assert.throws(()=>durableGate(file,()=>now));
 }finally{rmSync(dir,{recursive:true,force:true});}
});
test("local authenticated API obeys source rate limit with no retry",async()=>{
 const dir=mkdtempSync(join(tmpdir(),"torrentx-fixture-"));
 let now=100000,calls=0;
 const token="x".repeat(64);
 class Adapter{constructor(http){this.http=http;}async search(r){await this.http.text("https://btdig.com/search?q="+encodeURIComponent(r.intent.query),r.signal);return [];}}
 const server=createTorrentxServer({Adapter,token,statePath:join(dir,"state.json"),clock:()=>now,
  transport:async()=>{calls++;return new Response("",{status:429,headers:{"retry-after":"120"}});}});
 await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
 const url="http://127.0.0.1:"+server.address().port+"/api/search?q=Ubuntu";
 const headers={authorization:"Bearer "+token};
 try{
  assert.equal((await fetch(url)).status,401);
  assert.equal((await fetch(url,{headers})).status,429);assert.equal(calls,0);
  now+=31000;
  const limited=await fetch(url,{headers});
  assert.equal(limited.status,429);assert.equal((await limited.json()).error,"SOURCE_RATE_LIMIT");
  assert.equal(limited.headers.get("retry-after"),"120");
  const pacing=await fetch(url,{headers});assert.equal((await pacing.json()).error,"LOCAL_COOLDOWN");
  assert.equal(calls,1);
 }finally{await new Promise(resolve=>server.close(resolve));rmSync(dir,{recursive:true,force:true});}
});
