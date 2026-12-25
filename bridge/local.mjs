/* Loopback-only bridge for documented-in-project Bedrock WebSocket messages. */
import { randomBytes, randomUUID, generateKeyPairSync, createPublicKey, diffieHellman, createHash, createCipheriv, createDecipheriv } from "node:crypto";
import { createInterface } from "node:readline";
import { once } from "node:events";
import { WebSocketServer } from "ws";
const input=createInterface({input:process.stdin,crlfDelay:Infinity});
const write=(event,extra={})=>process.stdout.write(JSON.stringify({event,...extra})+"\n");
const encryptedProtocol="com.microsoft.minecraft.wsencrypt";
const channels=new WeakMap(), negotiationKeys=new WeakMap();
const decoder=new TextDecoder("utf-8",{fatal:true});
let pairKeys=null;
const wss=new WebSocketServer({host:"127.0.0.1",port:0,maxPayload:65536,
 handleProtocols:offered=>offered.has(encryptedProtocol)?encryptedProtocol:false,
 verifyClient:({req})=>valid(req)});
const requests=new Map();
function installEncryptedChannel(socket, privateKey, salt, peerKeyText) {
  if (typeof peerKeyText !== "string" || peerKeyText.length > 256 ||
      !/^[A-Za-z0-9+/]+={0,2}$/.test(peerKeyText)) throw Error("Invalid Minecraft key.");
  const der=Buffer.from(peerKeyText,"base64");
  const canonical=der.toString("base64").replace(/=+$/,"");
  if(canonical!==peerKeyText.replace(/=+$/,"")) throw Error("Invalid Minecraft key encoding.");
  const peerPublic = createPublicKey({ key:der, format:"der", type:"spki" });
  if (peerPublic.asymmetricKeyType !== "ec" ||
      peerPublic.asymmetricKeyDetails?.namedCurve !== "secp384r1")
    throw Error("Unexpected key type from Minecraft.");
  const shared=diffieHellman({privateKey,publicKey:peerPublic});
  let key;
  try {
    const i=shared.findIndex(byte=>byte!==0);
    if(i<0)throw Error("Empty shared secret.");
    key=createHash("sha256").update(salt).update(shared.subarray(i)).digest();
    const iv=key.subarray(0,16);
    channels.set(socket,{
      tx:createCipheriv("aes-256-cfb8",key,iv),
      rx:createDecipheriv("aes-256-cfb8",key,iv),
      binary:true
    });
  } finally { shared.fill(0); if(key)key.fill(0); }
}
async function establishEncryptedChannel(socket) {
  const pair=negotiationKeys.get(socket);
  negotiationKeys.delete(socket);
  if(!pair)throw Error("No key prepared.");
  const {privateKey,publicKey}=pair;
  const salt=randomBytes(16);
  const publicBytes=publicKey.export({format:"der",type:"spki"});
  const unpadded=buf=>buf.toString("base64").replace(/=+$/,"");
  const exchange={socket,privateKey,salt,announcedKey:null};
  try{
    await rpc('enableencryption "'+unpadded(publicBytes)+'" "'+unpadded(salt)+'"',7000,exchange);
    if(!isOpen(socket)||!channels.has(socket))throw Error("Encrypted transport not established.");
  }finally{salt.fill(0);}
}
let peer=null, token, expires=0, worker=Promise.resolve(), ready=false, closing=false, keepQueued=false, revision=0, supportsDiagnostics=false, watchError=false, packVersion=null;
const stateNames=[null,"running","waiting","listening","complete"];
const reasons=[
 "ゲーム側で処理に失敗しました。詳しい内容はマイクラのチャットを確認してください。",
 "未定義の変数や関数を使っています。",
 "リストの位置か辞書のキーを確認してください。",
 "0で割ることはできません。",
 "1イベントで実行できる処理の上限を超えました。",
 "マイクラがコマンドを受理しませんでした。構文・対象・権限を確認してください。",
 "引数が無効か、対応範囲外の操作です。"
];
const reportsState=()=>packVersion==="1.0.0"||packVersion==="0.4.7";
const supportsTrace=()=>reportsState()||packVersion==="0.4.6";
let lastRunState=null, stateBusy=false;
let traceEnabled=true,traceBusy=false,traceEpoch=0,lastTrace=0,traceValues=[0];
const nap=ms=>new Promise(r=>setTimeout(r,ms));
const isOpen=socket=>Boolean(socket&&peer===socket&&socket.readyState===1&&!closing);
let pairTimer, welcomed=false, pendingStop=false, waitReason=null, resumeEvent="ready";
const status=(event,extra={})=>write(event,extra);
function clearPair(){
 clearTimeout(pairTimer);pairTimer=undefined;token=null;pairKeys=null;
}
function unavailable(message,code){return Object.assign(Error(message),{code});}
function pauseConnection(socket,reason){
 if(!isOpen(socket))return;
 ready=false;
 lastTrace=-1;
 lastRunState=null;
 if(waitReason===reason)return;
 waitReason=reason;
 status("waiting",{reason,canStop:welcomed&&resumeEvent==="running"&&!pendingStop});
}
async function probe(socket){
 if(!isOpen(socket)||ready)return;
 try{
  if(welcomed){
   try{
    // A Stop requested while paused takes precedence over reconnecting.
    if(!pendingStop)await ctl("keep");
    if(pendingStop)await ctl("stop");
   }
   catch(e){
    if(e.code!=="PACK_REJECTED")throw e;
    // Bedrock may expire its session during pause. Never replay a staged run.
    welcomed=false;resumeEvent="ready";watchError=false;
   }
  }
  const fresh=!welcomed;
  if(fresh){
   if(socket.protocol===encryptedProtocol&&!channels.has(socket)){
    try{await establishEncryptedChannel(socket);}
    catch{
     if(isOpen(socket)){
      write("error",{message:"Minecraftとの暗号化接続を開始できませんでした。接続コマンドを作り直してください。",connected:false});
      socket.close(1008);
     }
     return;
    }
    await nap(1500);
    if(!isOpen(socket))return;
    await success("list");
   }
   await ctl("hello");
  }
  if(!isOpen(socket))return;
  const stopped=pendingStop;
  if(stopped){pendingStop=false;resumeEvent="ready";watchError=false;}
  const restored=waitReason!==null;
  welcomed=true;ready=true;waitReason=null;
  status(resumeEvent,{restored,...(resumeEvent==="running"?{reportsState:reportsState()}:{}),...(stopped?{stopped:true}:{}),...(fresh?{diagnostics:supportsDiagnostics,packVersion}:{})});
 }catch(e){
  pauseConnection(socket,e.code==="OLD_PACK"?"old_pack":pendingStop?"operation":"unresponsive");
 }
}

const acceptedKeys=new WeakMap();
function valid(req){
 if(closing||peer||!token||Date.now()>expires)return false;
 let u;try{u=new URL(req.url,"http://127.0.0.1");}catch{return false;}
 if(u.pathname!=="/pyworld"||u.searchParams.size!==1||u.searchParams.get("pair")!==token)return false;
 if(pairKeys)acceptedKeys.set(req,pairKeys);
 clearPair();
 return true;
}
function generate(){
 if(peer||closing)return;
 clearPair();
 try{pairKeys=generateKeyPairSync("ec",{namedCurve:"secp384r1"});}
 catch{write("error",{message:"暗号化の準備に失敗しました。",connected:false});return;}
 token=randomBytes(24).toString("hex");expires=Date.now()+180000;
 pairTimer=setTimeout(()=>{clearPair();if(!peer&&!closing)status("pair_expired");},180000);
 pairTimer.unref();
 write("copy",{text:"/wsserver ws://127.0.0.1:"+wss.address().port+"/pyworld?pair="+token});
}
function rpc(line,timeout=5000,exchange=null){
 const socket=peer;
 return new Promise((resolve,reject)=>{
  if(!socket||socket.readyState!==1){reject(Error("接続されていません。"));return;}
  const channel=channels.get(socket);
  if(!exchange&&socket.protocol===encryptedProtocol&&!channel){reject(Error("Encrypted transport not established."));return;}
  const requestId=randomUUID();
  const timer=setTimeout(()=>{requests.delete(requestId);reject(unavailable("マイクラが応答しません。ゲームを再開してください。","RPC_TIMEOUT"));},timeout);
  requests.set(requestId,{resolve,reject,timer,exchange});
  const json=JSON.stringify(exchange
   ? {header:{version:1,requestId,messagePurpose:"commandRequest"},body:{version:1,commandLine:"/"+line}}
   : {header:{version:1,requestId,messagePurpose:"commandRequest",messageType:"commandRequest"},body:{version:1,commandLine:line,origin:{type:"player"}}});
  socket.send(channel?channel.tx.update(Buffer.from(json,"utf8")):json,{binary:channel?.binary??false},err=>{
   if(err){clearTimeout(timer);requests.delete(requestId);reject(err);}
  });
 });
}
const ticket=()=>"pw"+randomBytes(5).toString("hex");
async function success(command){
 const r=await rpc(command);
 if(r.statusCode!==0)throw Error("マイクラが転送命令を受け付けませんでした。");
}
async function confirm(key,code,socket){
 for(let i=0;i<32;i++){
  if(!isOpen(socket))throw Error("マイクラとの接続が終了しました。");
  if(code===47){
   for(const [number,version] of [[54,"1.0.0"],[53,"0.4.7"],[52,"0.4.6"],[51,"0.4.5"],[50,"0.4.4"],[49,"0.4.3"],[48,"0.4.2"],[47,"0.4.1"]]){
    const probe=await rpc("scoreboard players test "+key+" pworld_ind "+number+" "+number);
    if(probe.statusCode===0){
     await success("scoreboard players reset "+key+" pworld_ind");
     supportsDiagnostics=number>=48;
     packVersion=version;
     return;
    }
   }
  }
  if(code!==47){
   const a=await rpc("scoreboard players test "+key+" pworld_ind "+code+" "+code);
   if(a.statusCode===0){
    await success("scoreboard players reset "+key+" pworld_ind");
    return;
   }
  }
  if(code===47){
   const old=await rpc("scoreboard players test "+key+" pworld_ind 42 46");
   if(old.statusCode===0){
    await success("scoreboard players reset "+key+" pworld_ind");
    throw unavailable("実行パックが旧版です。1.0.0を有効にしてください。","OLD_PACK");
   }
  }
  const b=await rpc("scoreboard players test "+key+" pworld_ind -7 -7");
  if(b.statusCode===0){
   await rpc("scoreboard players reset "+key+" pworld_ind");
   throw unavailable("実行パックが命令を受理しませんでした。ゲームのチャットを確認してください。","PACK_REJECTED");
  }
  await nap(80);
 }
 throw unavailable("PyWorld Bridgeの実行パックが見つからないか、一時停止中です。","PACK_TIMEOUT");
}
async function ctl(verb,part="",key=ticket()){
 const socket=peer;
 await success("scriptevent pworldind:"+verb+" "+key+part);
 await confirm(key,verb==='hello'?47:42,socket);
}
function schedule(job,phase=""){
 worker=worker.then(job).catch(e=>{write("error",{message:e.message,phase,connected:ready});});
}
async function checkRuntime(){
 if(!watchError||!supportsDiagnostics)return;
 const activeRevision=revision;
 const score=(first,last)=>rpc("scoreboard players test pw_runtime_error pworld_ind "+first+" "+last);
 const stride=50001;
 const max=reportsState()?stride*reasons.length:stride;
 if((await score(1,max)).statusCode!==0)return;
 let lo=1,hi=max;
 while(lo<hi){
  const mid=(lo+hi)>>1;
  if((await score(lo,mid)).statusCode===0)hi=mid;else lo=mid+1;
 }
 await success("scoreboard players reset pw_runtime_error pworld_ind");
 watchError=false;
 if(activeRevision===revision){
  resumeEvent="ready";
  const reason=Math.floor((lo-1)/stride);
  write("runtime_error",{line:(lo-1)%stride,...(reportsState()?{reason:reasons[reason]}:{})});
 }
}
function traceCandidates(program){
 const lines=new Set();
 function scan(value){
  if(Array.isArray(value)){for(const part of value)scan(part);}
  else if(value&&typeof value==="object"){
   if(Number.isInteger(value.line)&&value.line>=1&&value.line<=50000)lines.add(value.line);
   for(const part of Object.values(value))scan(part);
  }
 }
 scan(program);
 const sorted=[...lines].sort((a,b)=>a-b);
 return [0,...sorted,...sorted.map(line=>line+50000),100001];
}
async function sampleRunState(){
 if(stateBusy||!reportsState()||!ready||resumeEvent!=="running")return;
 stateBusy=true;
 const socket=peer, stamp=revision, key=ticket();
 const current=()=>isOpen(socket)&&stamp===revision&&ready&&resumeEvent==="running";
 try{
  if((await rpc("scriptevent pworldind:state "+key,800)).statusCode!==0||!current())return;
  const score=(lo,hi=lo)=>rpc("scoreboard players test "+key+" pworld_ind "+lo+" "+hi,800);
  if(lastRunState&&((await score(lastRunState)).statusCode===0))return;
  if((await score(1,4)).statusCode!==0)return;
  let lo=1,hi=4;
  while(lo<hi&&current()){
   const mid=(lo+hi)>>1;
   if((await score(lo,mid)).statusCode===0)hi=mid;
   else lo=mid+1;
  }
  if(!current())return;
  lastRunState=lo;
  write("run_state",{state:stateNames[lo]});
  if(lo===4){resumeEvent="ready";watchError=false;}
 }catch{}finally{
  try{if(isOpen(socket))await rpc("scoreboard players reset "+key+" pworld_ind",800);}catch{}
  stateBusy=false;
 }
}
const stateTimer=setInterval(()=>{void sampleRunState();},700);
stateTimer.unref();
async function sampleTrace(){
 if(traceBusy||!traceEnabled||!ready||!supportsTrace()||resumeEvent!=="running")return;
 traceBusy=true;
 const socket=peer, stamp=revision, epoch=traceEpoch, candidates=traceValues, key=ticket();
 const current=()=>isOpen(socket)&&stamp===revision&&epoch===traceEpoch&&ready&&traceEnabled&&resumeEvent==="running";
 try{
  const sample=await rpc("scriptevent pworldind:trace "+key+" "+lastTrace,800);
  if(sample.statusCode!==0||!current())return;
  const score=(lo,hi)=>rpc("scoreboard players test "+key+" pworld_ind "+lo+" "+hi,800);
  if((await score(100001,100001)).statusCode===0)return;
  if((await score(0,100000)).statusCode!==0)return;
  let lo=0,hi=candidates.length-2;
  while(lo<hi&&current()){
   const mid=(lo+hi)>>1;
   if((await score(candidates[lo],candidates[mid])).statusCode===0)hi=mid;
   else lo=mid+1;
  }
  const value=candidates[lo];
  if(current()&&value!==lastTrace){
   lastTrace=value;
   write("trace",{line:value>50000?value-50000:value,recent:value>50000});
  }
 }catch{}finally{
  try{if(isOpen(socket))await rpc("scoreboard players reset "+key+" pworld_ind",800);}catch{}
  traceBusy=false;
 }
}
const traceTimer=setInterval(()=>{void sampleTrace();},350);
traceTimer.unref();

wss.on("connection",(socket,req)=>{
 if(socket.protocol===encryptedProtocol)negotiationKeys.set(socket,acceptedKeys.get(req));
 acceptedKeys.delete(req);
 peer=socket;ready=false;welcomed=false;waitReason=null;pendingStop=false;resumeEvent="ready";
 watchError=false;supportsDiagnostics=false;packVersion=null;lastTrace=0;write("handshake");
 socket.on("message",(bytes,isBinary)=>{
  const channel=channels.get(socket);
  if(channel&&!isBinary){socket.close(1007);return;}
  let m;
  try{m=JSON.parse(decoder.decode(channel?channel.rx.update(bytes):bytes));}
  catch{if(socket.protocol===encryptedProtocol)socket.close(1007);return;}
  const h=m?.header;
  const pending=requests.get(h?.requestId);
  if(pending?.exchange){
    const exchange=pending.exchange;
    if(exchange.socket!==socket||channels.has(socket))return;
    const key=m?.body?.publicKey;
    if(!isBinary&&h.messagePurpose==="ws:encrypt"&&typeof key==="string"&&key.length<=256&&!exchange.announcedKey){
      exchange.announcedKey=key;
      return;
    }
    if(!["commandResponse","error"].includes(h.messagePurpose))return;
    clearTimeout(pending.timer);requests.delete(h.requestId);
    try{
      const modern=typeof exchange.announcedKey==="string";
      const status=m?.body?.statusCode;
      const sameKey=typeof key==="string"&&key.replace(/=+$/,"")===exchange.announcedKey?.replace(/=+$/,"");
      if(isBinary||!modern||h.messagePurpose==="error"||
        !sameKey||(status!==0&&status!==undefined))throw Error("Encryption rejected.");
      installEncryptedChannel(socket,exchange.privateKey,exchange.salt,key);
      pending.resolve(m.body);
    }catch(error){pending.reject(error);socket.close(1008);}
    return;
  }
  if(socket.protocol===encryptedProtocol&&!channel)return;
  if(!["commandResponse","error"].includes(h?.messagePurpose)||!requests.has(h.requestId))return;
  const p=requests.get(h.requestId);
  clearTimeout(p.timer);requests.delete(h.requestId);
  if(typeof m.body?.statusCode!=="number")p.reject(Error("応答の形式が正しくありません。"));else p.resolve(m.body);
 });
 socket.on("error",()=>{socket.terminate();});
 socket.on("close",()=>{
  if(peer!==socket)return;
  peer=null;ready=false;revision++;
  for(const p of requests.values()){clearTimeout(p.timer);p.reject(Error("マイクラとの接続が終了しました。"));}
  requests.clear();write("idle");
 });
 schedule(()=>probe(socket));
});
const heartbeat=setInterval(()=>{
 const socket=peer;
 if(!isOpen(socket)||keepQueued)return;
 keepQueued=true;
 schedule(async()=>{
  try{
   if(!isOpen(socket))return;
   if(!ready){await probe(socket);return;}
   try{await ctl("keep");await checkRuntime();}
   catch(e){
    if(!isOpen(socket))return;
    if(resumeEvent==="armed")pendingStop=true;
    if(e.code==="PACK_REJECTED"&&!pendingStop){
     welcomed=false;resumeEvent="ready";watchError=false;
    }
    pauseConnection(socket,"unresponsive");
   }
  }finally{keepQueued=false;}
 });
},3000);
heartbeat.unref();
await once(wss,"listening");
write("idle");
input.on("line",line=>{
 let m;try{m=JSON.parse(line);}catch{return;}
 if(!m||typeof m!=="object")return;
 const socket=peer;
 if(m.action==="trace_mode"){
  traceEnabled=m.enabled===true;
  traceEpoch++;
  lastTrace=-1;
  if(!traceEnabled)write("trace",{line:0,recent:false});
  if(ready&&supportsTrace()&&resumeEvent==="running"){
   schedule(async()=>{if(isOpen(socket)&&ready&&resumeEvent==="running")await ctl("trace_mode",traceEnabled?" 1":" 0");},"trace_mode");
  }
  return;
 }
 if(m.action==="copy"){generate();return;}
 if(m.action==="disconnect"&&!ready){
  clearPair();
  if(socket)socket.close();
  else write("idle");
  return;
 }
 if(m.action==="quit"&&!ready){
  closing=true;clearPair();
  socket?.terminate();wss.close();input.close();process.stdin.pause();return;
 }
 // Never queue Start or Send while waiting. Stop is safe to defer.
 if(!ready){
  if(m.action==="stop"&&isOpen(socket)&&welcomed&&!pendingStop){
   revision++;pendingStop=true;watchError=false;resumeEvent="ready";
   pauseConnection(socket,"operation");
  }
  if(["stage","go","stop"].includes(m.action))return;
 }
 const mutates=["stage","stop","quit","disconnect"].includes(m.action);
 const stamp=mutates?++revision:revision;
 const current=()=>ready&&peer===socket&&stamp===revision&&!closing;
 schedule(async()=>{
  if(m.action==="quit"){
   closing=true;clearPair();
   try{if(ready&&peer===socket)await success("scriptevent pworldind:stop "+ticket());}catch{}
   peer?.terminate();wss.close();input.close();process.stdin.pause();return;
  }
  if(m.action==="disconnect"){
   if(peer!==socket)return;
   try{if(ready)await ctl("stop");}finally{
    if(peer===socket){clearPair();socket?.close();if(!socket)write("idle");}
   }
   return;
  }
  if(peer!==socket||!isOpen(socket))return;
  if(!ready){if(m.action==="stop")pendingStop=true;return;}
  try{
  if(m.action==="stage"){
   if(!current())return;
   watchError=false;resumeEvent="ready";
   if(typeof m.payload!=="string"||!/^[\x20-\x7e]{2,36000}$/.test(m.payload))throw Error("送信するデータが不正か大きすぎます。");
   lastTrace=0;
   traceValues=supportsTrace()?traceCandidates(JSON.parse(m.payload)):[0];
   const buf=Buffer.from(m.payload,"ascii"),key=ticket(), n=Math.ceil(buf.length/64);
   write("sending",{current:0,total:n});
   await ctl("open"," "+buf.length,key);
   for(let i=0;i<n;i++){
    if(!current())return;
    await success("scriptevent pworldind:part "+key+" "+i+" "+buf.subarray(i*64,(i+1)*64).toString("hex"));
    if(i===n-1||i%5===0)write("sending",{current:i+1,total:n});
   }
   if(!current())return;
   await ctl("stage","",key);
   if(current()){resumeEvent="armed";write("armed");}
  } else if(m.action==="go"&&current()){
   if(resumeEvent!=="armed")return;
   await ctl("go",supportsTrace()&&traceEnabled?" 1":"");if(current()){lastRunState=null;watchError=true;resumeEvent="running";write("running",{reportsState:reportsState()});}
  } else if(m.action==="stop"&&peer===socket){
   watchError=false;
   await ctl("stop");
   if(current()){resumeEvent="ready";write("ready",{stopped:true});}
  }
  }catch(e){
   if(!isOpen(socket))return;
   if(m.action==="stop"||["RPC_TIMEOUT","PACK_TIMEOUT"].includes(e.code)){
    pendingStop=true;watchError=false;resumeEvent="ready";
    pauseConnection(socket,"operation");
   }
   throw e;
  }
 },m.action);
});
input.on("close",()=>{if(!closing){closing=true;peer?.terminate();wss.close();}});
