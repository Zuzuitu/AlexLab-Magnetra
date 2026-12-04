import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import {webcrypto} from "node:crypto";

const source=readFileSync(new URL("../../web/app.js",import.meta.url),"utf8");
const magnet="magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567";
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{"content-type":"application/json"}});
function harness(fetcher,initialStorage={},query="",clockDate=Date,timer=(cb)=>setTimeout(cb,0)){
 const storage=new Map(Object.entries(initialStorage));
 const localStorage={
  getItem:key=>storage.get(key)??null,
  setItem:(key,value)=>storage.set(key,String(value)),
  removeItem:key=>storage.delete(key)
 };
 const makeElement=tag=>({
  tagName:tag,children:[],textContent:"",value:"",disabled:false,
  replaceChildren(...kids){this.children=[...kids]},append(...kids){this.children.push(...kids)},
  addEventListener(){},scrollIntoView(){},showModal(){},close(){},
  classList:{add(){},remove(){},toggle(){}}
 });
 const elements=new Map();
 const element=id=>{
  if(!elements.has(id))elements.set(id,makeElement("div"));
  return elements.get(id);
 };
 const sandbox={
  document:{getElementById:element,createElement:makeElement,addEventListener(){}},
  localStorage,
  location:{origin:"https://index.alexlab.media",search:query},
  fetch:fetcher,crypto:webcrypto,URL,URLSearchParams,AbortController,
  Response,DOMException,Date:clockDate,Promise,Set,Map,
  setTimeout:timer,clearTimeout,
 };
 runInNewContext(source+`
 renderResults=()=>{};
 renderProviderErrors=()=>{};
 toast=()=>{};
 globalThis.testing={state,search,sendMagnet,ensureMagnet,magnetIdentity,
  chooseProviders,orderedProviders,renderProviders,btdiggWaitMs,btdiggPacing,waitForBTDigg,
  selectedSearchItems,magnetFailureText,noResultsText,btdiggCooldownRemainingMs,recordBTDigg429,clearBTDigg429,resultDisplaySize,resultDisplayDate,
  // Test-only in-memory reactivation for retained BTDigg regression cases.
  // Never sent to the production runtime; every fetch is a synthetic fixture.
  enableRetainedBTDiggFixture:()=>hiddenIndexerIds.delete("btdigg")};
 `,sandbox,{filename:"web/app.js"});
 return {api:sandbox.testing,element,storage};
}
const tick=()=>new Promise(resolve=>setTimeout(resolve,10));

test("BTDigg source metadata is localized for display without mutating original fields",()=>{
 const {api}=harness(async()=>json({results:[]}));
 const source={
  provider:"btdigg",
  size:"844.22&nbsp;MB",
  date:"2주 전 발견",
 };
 assert.equal(api.resultDisplaySize(source),"844.22 MB");
 assert.match(api.resultDisplayDate(source),/2/);
 assert.match(api.resultDisplayDate(source),/săptămâni|săptămîni/);
 assert.deepEqual(source,{provider:"btdigg",size:"844.22&nbsp;MB",date:"2주 전 발견"});
 assert.equal(api.resultDisplaySize({provider:"btdigg",size:"1.24&#160;GB"}),"1.24 GB");
 assert.equal(api.resultDisplaySize({provider:"btdigg",size:"1.24&#xA0;GB"}),"1.24 GB");
 assert.equal(api.resultDisplaySize({provider:"btdigg",size:"1.24\u00a0GB"}),"1.24 GB");
 assert.equal(api.resultDisplayDate({provider:"btdigg",date:"2026-11-14"}),"2026-11-14");
 assert.equal(api.resultDisplayDate({provider:"elsewhere",date:"2주 전 발견"}),"2주 전 발견".slice(0,10));
 assert.equal(api.resultDisplaySize({provider:"elsewhere",size:"844.22&nbsp;MB"}),"844.22&nbsp;MB");
 assert.equal(api.resultDisplayDate({provider:"btdigg",date:"unknown relative date"}),"unknown re");
 assert.equal(api.resultDisplaySize({provider:"btdigg",size:"not a link &amp;"}),"not a link &amp;");
 assert.equal(api.resultDisplayDate({provider:"btdigg",date:null}),null);
});
test("sliding search pool starts the next provider without waiting for an unrelated timeout",async()=>{
 let releaseSlow;
 const slow=new Promise(resolve=>{releaseSlow=resolve;});
 const started=[];
 const {api,element}=harness(async(path)=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  started.push(id);
  if(id==="slow")await slow;
  return json({results:[{provider:id,name:id}],errors:[]});
 });
 element("query").value="ubuntu";element("category").value="all";
 api.state.selected=new Set(["slow","one","two","three","four"]);
 const pending=api.search();
 await tick();
 assert.deepEqual(started,["slow","one","two","three","four"]);
 assert.equal(api.state.items.length,4,"fast results stream while slow provider is still pending");
 releaseSlow();
 await pending;
 assert.equal(api.state.items.length,5);
 assert.equal(api.state.searching,false);
});

test("selecting every curated source issues exactly one request per provider including TPB",async()=>{
 const requested=[];let concurrent=0,maxConcurrent=0;
 const {api,element}=harness(async(path)=>{
  const url=new URL(path,"https://index.alexlab.media");
  const id=url.searchParams.get("providers");
  requested.push(id);concurrent++;maxConcurrent=Math.max(maxConcurrent,concurrent);
  await Promise.resolve();
  concurrent--;
  return json({results:[],stats:[{provider:id,ok:true,count:0}],errors:[]});
 });
 const all=["bt4g","knaben","torrentscsv","thepiratebay","internetarchive",
  "oxtorrent","torrent9","therarbag","nonameclub","0magnet"];
 element("query").value="lupin";element("category").value="all";
 api.state.selected=new Set(all);
 await api.search();
 assert.equal(requested.length,all.length,"no hidden extra search requests");
 assert.equal(new Set(requested).size,all.length,"no provider receives duplicate requests");
 assert.equal(requested.filter(id=>id==="thepiratebay").length,1);
 assert.ok(maxConcurrent<=3,"PWA bound to three parallel providers");
});
test("exact release takes precedence across ALL selected sources; alternatives only after completion",async()=>{
 let releaseSlow;
 const slow=new Promise(resolve=>{releaseSlow=resolve;});
 const {api,element}=harness(async(path)=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  if(id==="slow")await slow;
  if(id==="slow")return json({
   results:[{id:"s1",provider:"slow",name:"The Dog Stars 2026 1080p 10bit WEBRip x265 HEVC PSA"}],
   alternatives:[],stats:[{provider:id,ok:true,count:1,alternativeCount:0}],errors:[]
  });
  return json({
   results:[],alternatives:[{id:"f1",provider:"fast",name:"The Dog Stars 2026 1080p 10bit WEB-DL x265 OTHER",releaseMatch:"quality-alternative",fallbackRank:1,fallbackDifferences:["group"],fallbackActual:{resolution:"1080p",codec:"x265",bitDepth:"10bit"}}],
   fallbackCriteria:["1080p","x265","10bit"],requestedGroup:"PSA",
   stats:[{provider:id,ok:true,count:0,alternativeCount:1}],errors:[]
  });
 });
 element("query").value="The.Dog.Stars.2026.1080p.10bit.WEBRip.6CH.x265.HEVC-PSA";
 element("category").value="movies";
 api.state.selected=new Set(["fast","slow"]);
 const pending=api.search();
 await tick();
 assert.equal(api.state.items.length,0);
 assert.equal(api.state.alternativeItems.length,1);
 assert.equal(api.state.fallbackReady,false);
 assert.equal(api.selectedSearchItems().items.length,0,"no alternatives shown while exact search is pending");
 releaseSlow();
 await pending;
 assert.equal(api.state.items.length,1);
 assert.equal(api.state.fallbackReady,true);
 assert.deepEqual(Array.from(api.selectedSearchItems().items,x=>x.id),["s1"]);
 assert.equal(api.selectedSearchItems().showAlternatives,false);
});

test("when NO source has PSA, quality-only alternatives become visible without new requests",async()=>{
 let calls=0;
 const {api,element}=harness(async(path)=>{
  calls++;
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  return json({results:[],alternatives:[
   {id:id+":alternative",provider:id,name:"The Dog Stars 2026 1080p 10bit x265 OTHER",releaseMatch:"quality-alternative",fallbackRank:1,fallbackDifferences:["group"],fallbackActual:{resolution:"1080p",codec:"x265",bitDepth:"10bit"}}
  ],fallbackCriteria:["1080p","x265","10bit"],requestedGroup:"PSA",
  stats:[{provider:id,ok:true,count:0,alternativeCount:1}],errors:[]});
 });
 element("query").value="The.Dog.Stars.2026.1080p.10bit.WEBRip.6CH.x265.HEVC-PSA";
 element("category").value="movies";
 api.state.selected=new Set(["fast","other"]);
 await api.search();
 assert.equal(calls,2,"no automatic retries or second group-free source searches");
 assert.equal(api.state.items.length,0);
 assert.equal(api.selectedSearchItems().showAlternatives,true);
 assert.deepEqual(Array.from(api.selectedSearchItems().items,x=>x.provider),["fast","other"]);
 assert.deepEqual(Array.from(api.state.fallbackCriteria),["1080p","x265","10bit"]);
 assert.equal(api.state.sessionAudit.fast.state,"results");
});

test("PWA ranks alternatives GLOBALLY and chooses 1080p x264 before 720p x265",async()=>{
 const {api,element}=harness(async(path)=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  const item=id==="low"?{
   id:"lower",provider:id,name:"The Dog Stars 2026 720p x265 PSA",releaseMatch:"quality-alternative",fallbackRank:1000,
   fallbackDifferences:["resolution"],fallbackActual:{resolution:"720p",codec:"x265",bitDepth:"10bit"}
  }:{
   id:"codec",provider:id,name:"The Dog Stars 2026 1080p x264 PSA",releaseMatch:"quality-alternative",fallbackRank:200,
   fallbackDifferences:["codec"],fallbackActual:{resolution:"1080p",codec:"x264",bitDepth:"10bit"}
  };
  return json({results:[],alternatives:[item],stats:[{provider:id,ok:true,count:0,alternativeCount:1}],errors:[]});
 });
 element("query").value="The Dog Stars 2026 1080p x265 10bit PSA";
 element("category").value="movies";
 api.state.selected=new Set(["low","codec"]);
 await api.search();
 assert.equal(api.selectedSearchItems().showAlternatives,true);
 assert.deepEqual(Array.from(api.selectedSearchItems().items,x=>x.id),["codec"],
  "1080p x264 must be shown instead of 720p x265 when exact is missing");
 assert.equal(api.state.alternativeItems.length,2,"lower ranked source results are retained but not mixed");
});

test("fallback tiers are never displayed before search completion or when exact exists",async()=>{
 let release;
 const pendingSource=new Promise(resolve=>{release=resolve;});
 const {api,element}=harness(async(path)=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  if(id==="slow")await pendingSource;
  return json(id==="slow"
   ?{results:[{id:"exact",provider:id,name:"The Dog Stars 2026 1080p x265 10bit PSA"}],
      alternatives:[],stats:[{provider:id,ok:true,count:1}],errors:[]}
   :{results:[],alternatives:[{id:"fallback",provider:id,name:"The Dog Stars 2026 720p x265 PSA",releaseMatch:"quality-alternative",
     fallbackRank:1000,fallbackDifferences:["resolution"]}],
      stats:[{provider:id,ok:true,count:0,alternativeCount:1}],errors:[]});
 });
 element("query").value="The Dog Stars 2026 1080p x265 10bit PSA";
 api.state.selected=new Set(["fast","slow"]);
 const task=api.search();
 await tick();
 assert.equal(api.selectedSearchItems().showAlternatives,false);
 release();
 await task;
 assert.equal(api.selectedSearchItems().showAlternatives,false);
 assert.deepEqual(Array.from(api.selectedSearchItems().items,x=>x.id),["exact"]);
});

test("cancel search preserves completed results but ignores late and stale responses",async()=>{
 let releaseSlow;
 const slow=new Promise(resolve=>{releaseSlow=resolve;});
 const {api,element}=harness(async(path)=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  if(id==="slow")await slow; // hostile transport ignores AbortSignal
  return json({results:[{provider:id,name:id}],errors:[]});
 });
 element("query").value="ubuntu";element("category").value="all";
 api.state.selected=new Set(["fast","slow"]);
 const pending=api.search();
 await tick();
 assert.equal(api.state.items.length,1);
 await api.search(); // pressing Search again while busy means Cancel
 releaseSlow();
 await pending;
 assert.deepEqual(Array.from(api.state.items,x=>x.provider),["fast"]);
 assert.equal(api.state.searching,false);
 assert.match(element("notice").textContent,/cancelled/i);
});

test("Companion dispatch blocks concurrent repeat taps and reuses idempotency ID",async()=>{
 let release;
 const gate=new Promise(resolve=>{release=resolve;});
 const submissions=[];
 const {api}=harness(async(path,options)=>{
  if(path==="/api/companion/magnet"){
   const body=JSON.parse(options.body);
   submissions.push(body);
   if(submissions.length===1)await gate;
   return json({ok:true,queued:true,duplicate:submissions.length>1,id:"receipt-test-1"},202);
  }
  if(path==="/api/companion/status")return json({ok:true,lastResult:{id:"receipt-test-1",ok:true}});
  throw Error("unexpected fetch "+path);
 });
 api.state.pairing={deviceId:"D".repeat(20),token:"T".repeat(26),autoStart:false};
 const button=()=>({textContent:"Send to Flud",disabled:false,title:""});
 const a=api.sendMagnet({id:"provider:a",magnet},button());
 await tick();
 const b=api.sendMagnet({id:"provider:b",magnet},button());
 await b;
 assert.equal(submissions.length,1,"equivalent magnets cannot be queued concurrently");
 release();
 await a;
 await api.sendMagnet({id:"provider:c",magnet},button());
 assert.equal(submissions.length,2);
 assert.equal(submissions[0].requestId,submissions[1].requestId,"relay request ID must remain stable for 110 seconds");
 assert.equal(api.magnetIdentity(magnet,"device"),api.magnetIdentity(magnet.toUpperCase().replace("MAGNET:?","magnet:?"),"device"));
});

test("provider picker uses current browser-session outcomes without triggering additional probes",async()=>{
 let requests=0;
 const {api,element}=harness(async(path)=>{
  requests++;
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  if(id==="bt4g")return json({results:[{provider:id,name:"Ubuntu fixture"}],
   stats:[{provider:id,count:1,ok:true}],errors:[]});
  return json({results:[],stats:[{provider:id,count:0,ok:false}],
   errors:[{provider:id,code:"TIMEOUT",message:"Provider timed out."}]});
 });
 element("query").value="ubuntu";
 element("category").value="all";
 api.state.selected=new Set(["bt4g","other"]);
 await api.search();
 assert.equal(api.state.sessionAudit.bt4g.state,"results");
 assert.equal(api.state.sessionAudit.bt4g.count,1);
 assert.equal(api.state.sessionAudit.other.state,"error");
 assert.equal(requests,2,"rendering status badges must not ping providers");
});


test("owner-pinned sources outrank audit, while unpinned latest results precede unknowns/errors",()=>{
 const {api,element}=harness(async()=>json({}));
 const p=(id,name,category)=>({id,name,ported:true,lastAudit:{state:category}});
 api.state.providers=[
  p("zeta","Zeta","error"),
  p("torrentscsv","TorrentsCSV","results"),
  p("unknown","Unknown","empty-unverified"),
  p("bt4g","BT4G","results"),
  p("knaben","Knaben","results"),
  p("alpha","Alpha","error")
 ];
 assert.deepEqual(Array.from(api.orderedProviders(api.state.providers),p=>p.id),
  ["bt4g","knaben","torrentscsv","unknown","alpha","zeta"]);
 api.state.sessionAudit.alpha={state:"results",count:1,at:"now"};
 assert.deepEqual(Array.from(api.orderedProviders(api.state.providers),p=>p.id),
  ["bt4g","knaben","torrentscsv","alpha","unknown","zeta"],
  "a successful in-session search improves unpinned ordering without outranking owner-pinned sources");
 api.renderProviders();
 assert.equal(element("providerGrid").children.length,6);
 assert.equal(element("providerGrid").children[0].children[0].children[1].textContent,"BT4G");
});

test("fresh profiles include BT4G, legacy defaults migrate, custom selection remains user-owned",()=>{
 const all=["btdigg","bt4g","knaben","torrentscsv","thepiratebay","internetarchive","custom"];
 const providers=all.map(id=>({id,ported:true}));
 const create=(stored)=>{
  const initial=stored===undefined?{}:{"magnetra.providers.v1":JSON.stringify(stored)};
  const h=harness(async()=>json({}),initial);
  h.api.state.providers=providers;
  h.api.chooseProviders();
  return {selected:Array.from(h.api.state.selected),stored:JSON.parse(h.storage.get("magnetra.providers.v1"))};
 };
 const defaults=["bt4g","knaben","torrentscsv","thepiratebay","internetarchive"];
 assert.deepEqual(create().selected,defaults);
 assert.deepEqual(create(["knaben","torrentscsv","thepiratebay","internetarchive"]).selected,defaults);
 assert.deepEqual(create(["custom","knaben"]).selected,["custom","knaben"]);
 assert.deepEqual(create(["btdigg"]).selected,["bt4g"]);
 assert.deepEqual(create(["custom","knaben"]).stored,["custom","knaben"]);
});

test("rapid BTDigg distinct searches wait locally and aborted waits never reach the API",async()=>{
 let calls=0;
 const {api}=harness(async()=>{calls++;return json({results:[],stats:[],errors:[]});});
 const now=Date.now();
 api.btdiggPacing.nextAllowedAt=now+30_000;
 api.btdiggPacing.lastGoodQuery=null;
 assert.ok(api.btdiggWaitMs("new term",now)>=29_900);
 api.btdiggPacing.lastGoodQuery="ubuntu";
 api.btdiggPacing.lastGoodUntil=now+60000;
 assert.equal(api.btdiggWaitMs("ubuntu",now),0,"reuse cached proven same-query results");
 assert.ok(api.btdiggWaitMs("different",now)>=29_900);
 const controller=new AbortController();
 const pending=api.waitForBTDigg("different",controller.signal);
 controller.abort();
 await assert.rejects(pending,/cancelled/i);
 assert.equal(calls,0,"cancelled, not-yet-sent searches do not hit Rock64");
});



test("BTDigg 30s gap is anchored at dispatch even when source result arrives 45s later",async()=>{
 let now=1_700_000_000_000;
 class FakeDate extends Date{static now(){return now;}}
 let resolveFirst;
 const requests=[];
 const {api,element}=harness(async(path)=>{
  requests.push({query:new URL(path,"https://index.alexlab.media").searchParams.get("q"),at:now});
  if(requests.length===1)return await new Promise(resolve=>{resolveFirst=resolve;});
  return json({results:[{id:"fixture2",provider:"btdigg",name:"Second result"}],
   stats:[{provider:"btdigg",ok:true,count:1}],errors:[]});
 },{},"",FakeDate);
 element("query").value="The Dog Stars 1080p";
 element("category").value="movies";
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg"]);
 const first=api.search();
 await tick();
 assert.equal(requests.length,1);
 assert.equal(api.btdiggPacing.nextAllowedAt,now+30_000,
  "stamp exactly at the FIRST outgoing PWA request");
 now+=45_000; // CAPTCHA or slow backend consumed the entire minimum interval.
 resolveFirst(json({results:[{id:"fixture1",provider:"btdigg",name:"First result"}],
  stats:[{provider:"btdigg",ok:true,count:1}],errors:[]}));
 await first;
 assert.equal(api.btdiggWaitMs("Completely different title",now),0,
  "response completion must not start a NEW 30-second countdown");
 element("query").value="Completely different title";
 await api.search();
 assert.equal(requests.length,2,"new query dispatched immediately after long first request");
 assert.equal(requests[1].at-now,0);
 assert.equal(api.btdiggPacing.nextAllowedAt,now+30_000);
});

test("fast successful BTDigg request retains only unelapsed portion of original 30s",async()=>{
 let now=1_700_000_000_000;
 class FakeDate extends Date{static now(){return now;}}
 let resolveFirst;
 const {api,element}=harness(async()=>new Promise(resolve=>{resolveFirst=resolve}),{},"",FakeDate);
 element("query").value="First PSA title";
 element("category").value="movies";
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg"]);
 const pending=api.search();
 await tick();
 now+=9_000;
 resolveFirst(json({results:[],stats:[{provider:"btdigg",ok:true,count:0}],errors:[]}));
 await pending;
 assert.equal(api.btdiggWaitMs("Second title",now),21_000,
  "protect the source for remaining time only, not a fresh 30s");
 now+=21_000;
 assert.equal(api.btdiggWaitMs("Second title",now),0);
});

test("manual CAPTCHA after long response never re-arms a full 30s pacing penalty",async()=>{
 let now=1_700_000_000_000;
 class FakeDate extends Date{static now(){return now;}}
 let release;
 const {api,element}=harness(async()=>new Promise(resolve=>{release=resolve}),{},"",FakeDate);
 element("query").value="Current 1080p release";
 element("category").value="movies";
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg"]);
 const pending=api.search();
 await tick();
 now+=65_000; // Owner used embedded VNC to solve source challenge.
 release(json({results:[],stats:[{provider:"btdigg",ok:false,count:0}],
  errors:[{provider:"btdigg",code:"BTDIGG_CAPTCHA_REQUIRED",retryable:false}]}));
 await pending;
 assert.equal(api.btdiggWaitMs("New search",now),0);
 assert.equal(api.state.lastFailedSourcesCount,1);
 assert.equal(api.btdiggCooldownRemainingMs(now),0,
  "manual CAPTCHA is not a genuine source HTTP 429");
});

test("single guarded refusal retry timestamps second request, not slow completion",async()=>{
 let now=1_700_000_000_000;
 class FakeDate extends Date{static now(){return now;}}
 const sent=[];
 const timer=(cb)=>setTimeout(()=>{now+=30_000;cb()},0);
 const {api,element}=harness(async(path)=>{
  sent.push(now);
  if(sent.length===1)return json({results:[],stats:[{provider:"btdigg",ok:false,count:0}],
   errors:[{provider:"btdigg",code:"BTDIGG_VISIBLE_REFUSAL"}]});
  now+=50_000; // Final response (from second request) arrives much later.
  return json({results:[{id:"success",provider:"btdigg",name:"Fixture result"}],
   stats:[{provider:"btdigg",ok:true,count:1}],errors:[]});
 },{},"",FakeDate,timer);
 element("query").value="Test BTDigg";
 element("category").value="movies";
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg"]);
 await api.search();
 assert.deepEqual(sent,[1_700_000_000_000,1_700_000_030_000]);
 assert.equal(api.btdiggWaitMs("Next title",now),0,
  "after a slow retry, the time from its dispatch is already consumed");
 assert.equal(api.btdiggPacing.nextAllowedAt,1_700_000_060_000);
});

test("BTDigg local pacing cannot create a persistent 429; TPB results continue on both manual searches",async()=>{
 const calls=[];
 const {api,element,storage}=harness(async(path)=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  calls.push(id);
  if(id==="btdigg")return json({results:[],stats:[{provider:id,ok:false,count:0}],
   errors:[{provider:id,code:"BTDIGG_LOCAL_PACING",retryable:false,
    message:"BTDigg gateway is spacing requests; this does not prove an upstream source block."}]});
  assert.equal(id,"thepiratebay");
  return json({results:[{provider:id,id:id+":verified",name:"Source-owned TPB result"}],
   stats:[{provider:id,ok:true,count:1}],errors:[]});
 });
 element("query").value="The Dog Stars 2026 1080p x265 PSA";
 element("category").value="movies";
 api.state.providers=["btdigg","thepiratebay"].map(id=>({id,name:id,ported:true}));
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg","thepiratebay"]);
 await api.search();
 assert.deepEqual(calls.sort(),["btdigg","thepiratebay"]);
 assert.equal(storage.has("magnetra.btdigg-cooldown.v1"),false);
 assert.equal(api.btdiggCooldownRemainingMs(),0);
 assert.equal(api.state.selected.has("btdigg"),true);
 assert.equal(api.state.items.length,1);
 assert.equal(api.state.items[0].provider,"thepiratebay");
 assert.equal(api.state.lastFailedSourcesCount,1);
 // A second explicit user action may reattempt after the existing local
 // 30s pacing. No automatic retries, and no invented source results.
 await api.search();
 assert.equal(calls.filter(x=>x==="btdigg").length,2);
 assert.equal(calls.filter(x=>x==="thepiratebay").length,2);
 assert.equal(storage.has("magnetra.btdigg-cooldown.v1"),false);
});

test("BTDigg visible HTTP200 refusal yields one guarded new-tab retry within same user search",async()=>{
 let calls=0;
 const {api,element,storage}=harness(async()=>{
  calls++;
  return json({results:[],stats:[{provider:"btdigg",ok:false,count:0}],
   errors:[{provider:"btdigg",code:"BTDIGG_VISIBLE_REFUSAL",
    message:"BTDigg browser displays Too Many Requests."}]});
 });
 element("query").value="The Dog Stars 2026";
 element("category").value="movies";
 api.state.providers=[{id:"btdigg",name:"BTDigg",ported:true}];
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg"]);
 await api.search();
 assert.equal(calls,2,"one initial and exactly one deferred owner-scoped retry");
 assert.equal(api.btdiggCooldownRemainingMs(),0,
  "HTML Too Many Requests is not a confirmed origin HTTP 429");
 assert.equal(storage.has("magnetra.btdigg-cooldown.v1"),false);
 assert.equal(api.state.selected.has("btdigg"),true);
 assert.equal(api.state.sessionAudit.btdigg.state,"error");
 assert.equal(api.state.lastFailedSourcesCount,1,
  "second refusal must not duplicate source error");
 assert.ok(api.btdiggWaitMs("Different query")>29_000);
 await api.search(); // A NEW owner action permits at most one more bounded pair.
 assert.equal(calls,4,"each owner action has a strict maximum of 2 requests");
 assert.equal(api.btdiggCooldownRemainingMs(),0);
});

test("genuine BTDigg 429 never auto-deselects PSA source or causes hidden retry",async()=>{
 const requests=[];
 const fetcher=async(path)=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  requests.push(id);
  if(id==="btdigg")return json({results:[],stats:[{provider:id,ok:false,count:0}],
   errors:[{provider:id,code:"RATE_LIMIT",message:"Provider rate-limited this connection."}]});
  return json({results:[],stats:[{provider:id,ok:true,count:0}],errors:[]});
 };
 const {api,element,storage}=harness(fetcher);
 element("query").value="Resident Evil 2026 1080p 10bit PSA";
 element("category").value="movies";
 api.state.providers=["btdigg","knaben"].map(id=>({id,name:id,ported:true}));
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg","knaben"]);
 await api.search();
 assert.deepEqual([...requests].sort(),["btdigg","knaben"]);
 assert.equal(api.state.selected.has("btdigg"),true);
 assert.equal(api.state.pausedIds.has("btdigg"),false);
 assert.equal(api.btdiggCooldownRemainingMs()>0,true);
 const first=JSON.parse(storage.get("magnetra.btdigg-cooldown.v1"));
 assert.equal(first.strikes,1);
 assert.equal(first.until-first.failedAt,30_000);
 await api.search();
 assert.deepEqual([...requests].sort(),["btdigg","knaben","knaben"].sort(),
  "second user search may use other sources but MUST NOT fetch BTDigg during cooldown");
 assert.equal(api.state.selected.has("btdigg"),true);
 assert.equal(api.state.sessionAudit.btdigg.state,"cooldown");
 const restored=harness(fetcher,Object.fromEntries(storage));
 restored.element("query").value="Another PSA variant";
 restored.api.enableRetainedBTDiggFixture();
 restored.api.state.selected=new Set(["btdigg"]);
 await restored.api.search();
 assert.equal(requests.filter(x=>x==="btdigg").length,1,
  "cooldown persists across browser and tab reloads without auto-retry");
});

test("genuine BTDigg 429 cooldown expires only for a new user action",async()=>{
 let calls=0,fail=true;
 const {api,element,storage}=harness(async(path)=>{
  calls++;
  return json(fail?{results:[],stats:[{provider:"btdigg",ok:false}],
   errors:[{provider:"btdigg",code:"RATE_LIMIT"}]}
   :{results:[{provider:"btdigg",id:"verified",name:"PSA verified"}],
      stats:[{provider:"btdigg",ok:true,count:1}],errors:[]});
 });
 element("query").value="The Dog Stars PSA";
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg"]);
 await api.search();
 assert.equal(calls,1);
 assert.equal(JSON.parse(storage.get("magnetra.btdigg-cooldown.v1")).strikes,1);
 // Emulate an expired first cooldown without sleeping or sending source requests.
 const now=Date.now();
 storage.set("magnetra.btdigg-cooldown.v1",JSON.stringify({
  until:now-1000,failedAt:now-31_000,strikes:1
 }));
 await api.search();
 assert.equal(calls,2,"one additional fetch only after manual search");
 const second=JSON.parse(storage.get("magnetra.btdigg-cooldown.v1"));
 assert.equal(second.strikes,2);
 assert.equal(second.until-second.failedAt,30_000);
 fail=false;
 storage.set("magnetra.btdigg-cooldown.v1",JSON.stringify({
  until:now-1000,failedAt:now-31_000,strikes:2
 }));
 await api.search();
 assert.equal(calls,3);
 assert.equal(storage.has("magnetra.btdigg-cooldown.v1"),false,
  "successful upstream response clears prior 429 state");
});

test("legacy 60-to-300-second PWA BTDigg cooldown is ignored after 30s migration",async()=>{
 const source="magnetra.btdigg-cooldown.v1";
 const now=Date.now();
 const old={failedAt:now-61_000,until:now+90_000,strikes:2};
 const requests=[];
 const {api,storage,element}=harness(async(path)=>{
  requests.push(new URL(path,"https://index.alexlab.media").searchParams.get("providers"));
  return json({results:[],stats:[{provider:"btdigg",ok:true,count:0}],errors:[]});
 },{[source]:JSON.stringify(old)});
 element("query").value="The Dog Stars 2026 720p";
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg"]);
 assert.equal(api.btdiggCooldownRemainingMs(),0,
  "legacy 120-second record must not block this owner's PWA request");
 await api.search();
 assert.deepEqual(requests,["btdigg"]);
 assert.equal(storage.has(source),false,
  "live successful response clears prior legacy refusal record");
});

test("cached BTDigg source rows never masquerade as live 429 recovery",async()=>{
 const {api,element,storage}=harness(async()=>json({
  results:[{provider:"btdigg",id:"original",name:"Verified cached PSA"}],
  stats:[{provider:"btdigg",ok:true,count:1,cacheMode:"stale"}],
  errors:[],warnings:[{provider:"btdigg",code:"CACHED_AFTER_SOURCE_FAILURE",ageSeconds:300}]
 }));
 const now=Date.now();
 storage.set("magnetra.btdigg-cooldown.v1",JSON.stringify({
  until:now-1,failedAt:now-62000,strikes:1
 }));
 element("query").value="PSA cached only";
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg"]);
 await api.search();
 assert.equal(storage.has("magnetra.btdigg-cooldown.v1"),true,
  "stale source results are usable but do not prove a live upstream success");
 assert.equal(api.state.items.length,1);
 assert.equal(api.state.cacheWarnings.length,1);
});

test("production 50 OxTorrent and 20 Torrent9 card Resolve requests choose canonical details, not advertising magnetSource",async()=>{
 const submissions=[];
 const {api}=harness(async(path,options)=>{
  assert.equal(path,"/api/resolve");
  const body=JSON.parse(options.body);
  submissions.push(body);
  return json({provider:body.provider,magnet});
 });
 const cases=[
  ...Array.from({length:50},(_,i)=>({
   id:"oxtorrent:sample"+i,provider:"oxtorrent",
   details:"https://www.oxtorrent.co/torrent/"+(133995+i)+"/toy-story-5-2026-multi-ca-1080p",
   magnetSource:"https://www.oxtorrent.co/telecharger/advertising-"+i,
   torrentFile:"https://www.oxtorrent.co/telecharger/advertising-"+i
  })),
  ...Array.from({length:20},(_,i)=>({
   id:"torrent9:sample"+i,provider:"torrent9",
   details:"https://www7.torrent9.to/torrent/"+(133873+i)+"/hope-2026-multi-ca",
   magnetSource:"https://www7.torrent9.to/download/advertising-"+i,
   torrentFile:"https://www7.torrent9.to/download/advertising-"+i
  }))
 ];
 for(const item of cases) {
  const received=await api.ensureMagnet(item);
  assert.equal(received,magnet);
  assert.equal(item.magnet,magnet);
 }
 assert.equal(submissions.length,70);
 for(let i=0;i<submissions.length;i++){
  assert.equal(submissions[i].provider,cases[i].provider);
  assert.equal(submissions[i].details,cases[i].details,"must use original canonical details route");
  assert.notEqual(submissions[i].details,cases[i].magnetSource,"must never click provider advertising/download route");
 }
 // Already resolved BTIH must be returned without another HTTP request.
 await api.ensureMagnet(cases[0]);
 assert.equal(submissions.length,70);
});

test("original deferred magnetSource precedence remains unchanged for all other providers",async()=>{
 const requests=[];
 const {api}=harness(async(path,options)=>{
  assert.equal(path,"/api/resolve");
  requests.push(JSON.parse(options.body));
  return json({magnet});
 });
 const oldProvider={
  provider:"nyaasi",
  details:"https://nyaa.si/view/123456",
  magnetSource:"https://nyaa.si/download/123456.torrent"
 };
 assert.equal(await api.ensureMagnet(oldProvider),magnet);
 assert.equal(requests.length,1);
 assert.equal(requests[0].provider,"nyaasi");
 assert.equal(requests[0].details,oldProvider.magnetSource);
});

test("OxTorrent/Torrent9 missing canonical details fail closed without contacting advertising source",async()=>{
 const requests=[];
 const {api}=harness(async(path,options)=>{
  requests.push({path,options});
  throw Error("Unexpected remote call");
 });
 for(const provider of ["oxtorrent","torrent9"]){
  await assert.rejects(api.ensureMagnet({
   provider,details:null,magnetSource:"https://external.invalid/download"
  }),/Provider has no supported magnet or details link/i);
 }
 assert.equal(requests.length,0,"do not send ad/redirect URLs even to the backend");
});

test("TheRarBg diagnostic mode is explicit and does not change source URL or normal UI",async()=>{
 const detail="https://therarbg.com/post-detail/95bf8b/2026-10-20-cyberpunk-edgerunners-2-original-series-soundtrack-flac-44-1khz-24bit/";
 const seen=[];
 const diagnostic={build:"THERARBAG_IPHONE_DIAG_V1",detailFingerprint:"0123456789ab",
  htmlStage:"HTML_NO_BTIH",jsonStage:"JSON_HTTP_503",elapsedMs:31};
 const fail=async(path,options)=>{
  assert.equal(path,"/api/resolve");
  seen.push(options);
  return json({error:"TheRarBg magnet could not be resolved.",code:"DETAIL_NO_BTIH",
   diagnostic},502);
 };
 const diag=harness(fail,{},"?magnetra_diag=1");
 const item={provider:"therarbag",details:detail,magnet:null};
 await assert.rejects(diag.api.ensureMagnet(item),error=>{
  assert.equal(error.magnetraCode,"DETAIL_NO_BTIH");
  assert.equal(error.magnetraDiagnostic.detailFingerprint,"0123456789ab");
  const rendered=diag.api.magnetFailureText(item,error);
  assert.match(rendered,/HTML_NO_BTIH.*JSON_HTTP_503/);
  assert.doesNotMatch(rendered,/magnet:\\?|btih:|post-detail/);
  return true;
 });
 assert.equal(seen.length,1);
 assert.equal(JSON.parse(seen[0].body).details,detail);
 assert.equal(seen[0].headers["x-magnetra-resolve-diagnostic"],"owner-opt-in-20261024-v1");
 const plain=harness(fail);
 await assert.rejects(plain.api.ensureMagnet({provider:"therarbag",details:detail}),error=>{
  assert.ok(!error.magnetraDiagnostic);
  assert.doesNotMatch(plain.api.magnetFailureText(item,error),/Diagnostic:/);
  return true;
 });
 assert.equal(seen[1].headers["x-magnetra-resolve-diagnostic"],undefined);
});

test("UI discloses title-based search and does not claim an exact PSA release",()=>{
 assert.match(source,/state\.searchedAs=data\.searchedAs/);
 assert.match(source,/Some indexers searched by title: \{query\}\. Matching is checked against the original request\./);
 const i18n=readFileSync(new URL("../../web/i18n.js",import.meta.url),"utf8");
 assert.match(i18n,/Unele indexere au căutat după titlu: \{query\}/);
 assert.match(i18n,/Fonti interrogate per titolo: \{query\}/);
});
test("alternative search never reselects the failing TPB source",()=>{
 assert.match(source,/new Set\(visibleFailures\.map\(f=>f\.provider\)\)/);
 assert.match(source,/safeLive=live\.filter\(id=>!failed\.has\(id\)\)/);
 assert.doesNotMatch(source,/\["knaben","torrentscsv","thepiratebay"\]/);
 const i18n=readFileSync(new URL("../../web/i18n.js",import.meta.url),"utf8");
 assert.match(i18n,/ThePirateBay limitează momentan solicitările/);
 assert.match(i18n,/ThePirateBay limita temporaneamente le richieste/);
});

test("real error responses retain incomplete-search notice rather than false absence",async()=>{
 const {api,element}=harness(async path=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  if(id==="btdigg")return json({results:[],errors:[{provider:id,code:"TIMEOUT",message:"Source timed out"}],
   stats:[{provider:id,ok:false,count:0}]});
  if(id==="thepiratebay")return json({results:[],errors:[{provider:id,code:"RATE_LIMIT",message:"429"}],
   stats:[{provider:id,ok:false,count:0}]});
  return json({results:[],errors:[],stats:[{provider:id,ok:true,count:0}]});
 });
 element("query").value="The Dog Stars 2026";
 element("category").value="movies";
 api.enableRetainedBTDiggFixture();
 api.state.selected=new Set(["btdigg","thepiratebay","knaben"]);
 await api.search();
 assert.equal(api.state.lastFailedSourcesCount,2);
 assert.match(api.noResultsText(),/Search incomplete: 2 source\(s\) failed/);
 assert.equal(api.state.items.length,0);
 assert.ok(!api.state.pausedIds.has("btdigg"),"primary PSA source stays selected");
 assert.ok(api.state.selected.has("btdigg"));
 assert.ok(api.state.pausedIds.has("thepiratebay"));
 // A clean later search clears the incomplete state; no fake source success.
 api.state.selected=new Set(["knaben"]);
 await api.search();
 assert.equal(api.state.lastFailedSourcesCount,0);
 assert.match(api.noResultsText(),/^No matching titles/);
});

 test("owner pause filters stale BTDigg selections before the first API call",async()=>{
 const calls=[];
 const {api,element,storage}=harness(async(path)=>{
  const id=new URL(path,"https://index.alexlab.media").searchParams.get("providers");
  calls.push(id);
  return json({results:[],stats:[{provider:id,ok:true,count:0}],errors:[]});
 });
 api.state.providers=["btdigg","bt4g","knaben"].map(id=>({id,name:id,ported:true}));
 api.state.selected=new Set(["btdigg","bt4g","knaben"]);
 element("query").value="Ubuntu 24.04";
 element("category").value="all";
 await api.search();
 assert.deepEqual(calls.sort(),["bt4g","knaben"]);
 assert.equal(api.state.selected.has("btdigg"),false);
 assert.deepEqual(JSON.parse(storage.get("magnetra.providers.v1")),["bt4g","knaben"]);
 assert.equal(api.btdiggPacing.nextAllowedAt,0);
 });
