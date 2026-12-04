import test from "node:test";
import assert from "node:assert/strict";
import {parseBT4GRss,searchBT4GRss} from "../src/bt4g-rss.mjs";
import {searchProvider} from "../src/providers.mjs";
import {classifyProviderError,directSearchUrl} from "../src/provider-recovery.mjs";

const hash="0123456789abcdef0123456789abcdef01234567";
const mag="magnet:?xt=urn:btih:"+hash+"&dn=Ubuntu+24.04&tr=udp%3A%2F%2Ftracker.example%3A80";
const esc=s=>s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const item='<item><title>Ubuntu 24.04 &amp; Linux ISO</title><link>'+esc(mag)+
 '</link><guid>https://bt4gprx.com/magnet/example</guid>'+
 '<pubDate>Tue, 03 Nov 2026 14:38:50 -0000</pubDate>'+
 '<description>'+esc("Ubuntu ISO<br>6.20GB<br>Archive file<br>"+hash)+'</description></item>';
const rss=body=>'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'+
 '<title>BT4G - Search RSS</title><link>https://bt4gprx.com/search?page=rss</link>'+body+'</channel></rss>';
const res=(body,type="application/rss+xml")=>new Response(body,{status:200,headers:{"content-type":type}});

test("native RSS carries source-owned magnet, size and date; unknown swarm stays null",async()=>{
 const seen=[];
 const rows=await searchProvider("bt4g","Ubuntu 24.04","all",async(url,options)=>{
  seen.push(url);
  assert.equal(url,"https://bt4gprx.com/search?q=Ubuntu%2024.04&page=rss");
  assert.equal(options.method,"GET");
  assert.equal(options.redirect,"manual");
  assert.match(options.headers.accept,/application\/rss\+xml/);
  assert.equal(options.headers["user-agent"],"AlexLab-Magnetra/1.0 RSS reader");
  assert.equal(options.headers.cookie,undefined);
  return res(rss(item));
 });
 assert.equal(seen.length,1);
 assert.deepEqual(rows,[{id:"bt4g:"+hash,provider:"bt4g",name:"Ubuntu 24.04 & Linux ISO",
  size:"6.20 GB",date:"2026-11-03T14:38:50.000Z",seeders:null,peers:null,category:"other",
  magnet:mag,details:"https://bt4gprx.com/magnet/example",magnetSource:null,torrentFile:null}]);
 assert.match(directSearchUrl("bt4g","Ubuntu 24.04"),/^https:\/\/bt4gprx\.com\/search\?q=Ubuntu%2024.04/);
});

test("CDATA and escaped XML are decoded exactly once; duplicate info hashes deduplicate",()=>{
 const cdata=item.replace("<link>"+esc(mag)+"</link>","<link><![CDATA["+mag+"]]></link>");
 const rows=parseBT4GRss(rss(cdata+item));
 assert.equal(rows.length,1);
 assert.equal(rows[0].magnet,mag);
 assert.deepEqual(parseBT4GRss(rss("")),[]);
});

test("different source GUID cannot become an outbound detail link",()=>{
 const rows=parseBT4GRss(rss(item.replace("https://bt4gprx.com/magnet/example","https://example.invalid/")));
 assert.equal(rows[0].details,null);
 assert.equal(rows[0].magnet,mag);
});

test("never synthesize missing or conflicting magnet, or parse a challenge as zero results",()=>{
 assert.throws(()=>parseBT4GRss(rss(item.replace(esc(mag),"https://example.invalid/"))),/no valid items/);
 assert.throws(()=>parseBT4GRss(rss(item.replace("br&gt;"+hash,"br&gt;"+"a".repeat(40)))),/no valid items/);
 assert.throws(()=>parseBT4GRss("<html><title>Checking your browser</title></html>"),/invalid BT4G RSS/);
 assert.throws(()=>parseBT4GRss(rss(item).replace("</item>","")),/invalid BT4G RSS/);
 assert.throws(()=>parseBT4GRss('<!DOCTYPE rss SYSTEM "https://example.invalid/evil">'+rss(item)),/invalid BT4G RSS/);
 assert.throws(()=>parseBT4GRss(rss(item.replace("Linux ISO","&xxe;"))),/invalid BT4G RSS/);
});

test("real RSS refusals stay terminal, no HTML/proxy fallback and no redirect follow",async()=>{
 for(const [status,code] of [[401,"ACCESS_DENIED"],[403,"ACCESS_DENIED"],[429,"RATE_LIMIT"],[302,"REDIRECT_BLOCKED"]]){
  let count=0;
  await assert.rejects(searchBT4GRss("Ubuntu 24.04",async(url,options)=>{
   count++;
   assert.equal(new URL(url).origin,"https://bt4gprx.com");
   assert.equal(new URL(url).searchParams.get("page"),"rss");
   assert.equal(options.redirect,"manual");
   return new Response("",{status,headers:{location:"https://example.invalid/","retry-after":"600"}});
  }),err=>{assert.equal(classifyProviderError(err).code,code);return true;});
  assert.equal(count,1);
 }
});

test("HTML content and challenge headers rejected, with no second request",async()=>{
 for(const response of [
  res("<html>refused</html>","text/html"),
  new Response(rss(item),{headers:{"content-type":"application/rss+xml","cf-mitigated":"challenge"}})
 ]){
  let count=0;
  await assert.rejects(searchBT4GRss("Ubuntu",async()=>{count++;return response;}),/RSS|challenge/);
  assert.equal(count,1);
 }
});

test("query is encoded as data and a valid text/plain XML feed is accepted",async()=>{
 let count=0;
 const rows=await searchBT4GRss("Ubuntu & Linux",async(url)=>{
  count++;
  assert.equal(new URL(url).searchParams.get("q"),"Ubuntu & Linux");
  assert.deepEqual([...new URL(url).searchParams.keys()],["q","page"]);
  return res(rss(item),"text/plain; charset=UTF-8");
 });
 assert.equal(count,1);assert.equal(rows.length,1);
});

test("RSS body bound enforced even when Content-Length is absent",async()=>{
 await assert.rejects(searchBT4GRss("Ubuntu",async()=>res("x".repeat(2_000_001))),/too large/);
});
