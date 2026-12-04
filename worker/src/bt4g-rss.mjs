// BT4G's explicitly published RSS reader interface. No browser impersonation,
// cookies, HTML fallback, alternate domains, proxy rotation or retry on refusal.
export const BT4G_ORIGIN="https://bt4gprx.com";
const MAX_BYTES=2_000_000;
const MAX_RESULTS=100;
const MAX_FIELD=16_384;
const MAX_TOKENS=150_000;
const FIELDS=new Set(["title","link","guid","description","pubDate"]);
const HASH=/^(?:[a-f0-9]{40}|[a-z2-7]{32})$/i;

function invalid(){throw Error("provider returned invalid BT4G RSS");}
function decodeXml(s){
 return s.replace(/&(?:#x[0-9a-fA-F]+|#[0-9]+|[A-Za-z][A-Za-z0-9]*);|&/g,entity=>{
  const named={"&amp;":"&","&lt;":"<","&gt;":">","&quot;":'"',"&apos;":"'"};
  if(Object.hasOwn(named,entity))return named[entity];
  if(!entity.startsWith("&#"))return invalid();
  const hex=entity.startsWith("&#x");
  const cp=parseInt(entity.slice(hex?3:2,-1),hex?16:10);
  if(!Number.isInteger(cp)||!(cp===9||cp===10||cp===13||
     (cp>=32&&cp<=0xd7ff)||(cp>=0xe000&&cp<=0xfffd)||(cp>=0x10000&&cp<=0x10ffff)))return invalid();
  return String.fromCodePoint(cp);
 });
}
function itemFromFields(row){
 const name=String(row.title||"").trim();
 const magnet=String(row.link||"").trim();
 if(!name||name.length>2000||!magnet.startsWith("magnet:?")||
    magnet.length>12000||/[\x00-\x20\x7f]/.test(magnet))return null;
 const hashes=new URLSearchParams(magnet.slice(8)).getAll("xt")
  .filter(x=>/^urn:btih:/i.test(x)).map(x=>x.slice(9));
 if(hashes.length!==1||!HASH.test(hashes[0]))return null;
 const hash=hashes[0].toLowerCase();
 const parts=String(row.description||"").split(/<br\s*\/?>/i).map(x=>x.trim());
 // A source-supplied conflicting info hash must never be silently corrected.
 if(HASH.test(parts[3]||"")&&parts[3].length===hash.length&&parts[3].toLowerCase()!==hash)return null;
 const size=parts[1]||"";
 const sizeMatch=size.match(/^(\d+(?:[.,]\d+)?)\s*(B|[KMGTP]i?B)$/i);
 const category=({"movie":"movies","video":"movies","audio":"music","music":"music",
  "app":"apps","application":"apps","archive file":"other","other":"other",
  "doc":"books","document":"books"})[String(parts[2]||"").toLowerCase()]||"all";
 let details=null;
 try{
  const url=new URL(row.guid);
  if(url.origin===BT4G_ORIGIN&&!url.username&&!url.password&&!url.hash&&url.href.length<=1500)
   details=url.href;
 }catch{}
 const date=Date.parse(row.pubDate||"");
 return {id:hash,name,magnet,details,
  size:sizeMatch?sizeMatch[1]+" "+sizeMatch[2]:null,
  date:Number.isFinite(date)?new Date(date).toISOString():null,
  category,seeders:null,peers:null};
}

/** Bounded, dependency-free reader for the RSS 2.0 subset emitted by BT4G.
 * Only direct channel/item children are data; entities are decoded exactly
 * once. Reject DTDs, declarations other than XML, malformed nesting, and
 * non-RSS responses. No XML external entities, network access or HTML runtime.
 */
export function parseBT4GRss(input){
 if(typeof input!=="string"||!input.length||input.length>MAX_BYTES)return invalid();
 const xml=input.replace(/^\uFEFF/,"");
 const token=/<!--[\s\S]*?-->|<!\[CDATA\[[\s\S]*?\]\]>|<\?xml(?:\s[^?]*)?\?>|<\/[A-Za-z_][\w:.-]*\s*>|<[A-Za-z_][\w:.-]*(?:\s+[A-Za-z_][\w:.-]*\s*=\s*(?:"[^"<]*"|'[^'<]*'))*\s*\/?>|[^<]+/gy;
 const stack=[],results=[],seen=new Set();
 let pos=0,count=0,rootSeen=false,channelSeen=false,declaration=false,row=null,items=0,validItems=0;
 function append(value){
  const top=stack.at(-1);
  if(!top){if(value.trim())invalid();return;}
  if(top.field){
   row[top.field]+=value;
   if(row[top.field].length>MAX_FIELD)invalid();
  }
 }
 function close(name){
  const top=stack.pop();
  if(!top||top.name!==name)invalid();
  if(top.item){
   const item=itemFromFields(row);
   if(item){
    validItems++;
    if(!seen.has(item.id)&&results.length<MAX_RESULTS){
     seen.add(item.id);results.push(item);
    }
   }
   row=null;
  }
 }
 while(pos<xml.length){
  if(++count>MAX_TOKENS)invalid();
  token.lastIndex=pos;
  const next=token.exec(xml);
  if(!next)invalid();
  const t=next[0];
  pos=token.lastIndex;
  if(t.startsWith("<!--"))continue;
  if(t.startsWith("<?xml")){
   if(rootSeen||declaration||stack.length||xml.slice(0,next.index).trim())invalid();
   declaration=true;continue;
  }
  if(t.startsWith("<![CDATA[")){
   if(!stack.length)invalid();
   append(t.slice(9,-3));continue;
  }
  if(t.startsWith("</")){
   close(t.match(/^<\/([A-Za-z_][\w:.-]*)/)[1]);continue;
  }
  if(t.startsWith("<")){
   const name=t.match(/^<([A-Za-z_][\w:.-]*)/)[1];
   const parent=stack.at(-1),depth=stack.length;
   const selfClosing=/\/>$/.test(t);
   if(depth===0){
    if(rootSeen||name!=="rss")invalid();
    rootSeen=true;
   }else if(depth===1){
    if(name!=="channel"||channelSeen)invalid();
    channelSeen=true;
   }
   if(parent?.field){
    // Escaped or CDATA <br> is the documented description separator.
    // Also accept an actual XML self-closing br inside description only.
    if(parent.field==="description"&&name==="br"&&selfClosing){
     append("<br>");continue;
    }
    invalid();
   }
   if(depth>=24)invalid();
   const frame={name};
   if(depth===2&&parent.name==="channel"&&name==="item"){
    row=Object.create(null);frame.item=true;items++;
   }
   if(depth===3&&parent.item&&FIELDS.has(name)){
    if(Object.hasOwn(row,name))invalid();
    row[name]="";frame.field=name;
   }
   stack.push(frame);
   if(selfClosing)close(name);
   continue;
  }
  append(decodeXml(t));
 }
 if(stack.length||!rootSeen||!channelSeen)invalid();
 if(items&&!validItems)throw Error("provider BT4G RSS contained no valid items");
 return results;
}

async function boundedBody(response){
 const length=Number(response.headers.get("content-length")||0);
 if(length>MAX_BYTES)throw Error("provider RSS response too large");
 if(!response.body)invalid();
 const reader=response.body.getReader(),decoder=new TextDecoder("utf-8",{fatal:true});
 let size=0,text="";
 try{
  for(;;){
   const {done,value}=await reader.read();
   if(done)break;
   size+=value.byteLength;
   if(size>MAX_BYTES)throw Error("provider RSS response too large");
   text+=decoder.decode(value,{stream:true});
  }
  return text+decoder.decode();
 }catch(err){
  try{await reader.cancel();}catch{}
  throw err;
 }finally{reader.releaseLock();}
}

export async function searchBT4GRss(query,fetcher=fetch){
 if(typeof query!=="string"||query.trim().length<2||query.length>180)throw Error("invalid query");
 const url=BT4G_ORIGIN+"/search?q="+encodeURIComponent(query.trim())+"&page=rss";
 // The RSS link is the published reader interface. One explicit request only.
 // If the feed denies automated access, propagate its real refusal unchanged.
 const response=await fetcher(url,{
  method:"GET",redirect:"manual",signal:AbortSignal.timeout(11000),
  headers:{"accept":"application/rss+xml, application/xml, text/xml;q=0.9, text/plain;q=0.5",
   "user-agent":"AlexLab-Magnetra/1.0 RSS reader"}
 });
 if(response.status>=300&&response.status<400)throw Error("provider RSS redirect refused");
 if(!response.ok)throw Error("provider HTTP "+response.status);
 if(response.headers.get("cf-mitigated")==="challenge")throw Error("provider anti-bot challenge");
 const type=(response.headers.get("content-type")||"").split(";")[0].trim().toLowerCase();
 if(!["application/rss+xml","application/xml","text/xml","text/plain"].includes(type))
  throw Error("provider did not return BT4G RSS");
 return parseBT4GRss(await boundedBody(response));
}
