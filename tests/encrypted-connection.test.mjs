import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { once } from "node:events";
import { createPublicKey, generateKeyPairSync, diffieHellman, createHash, createCipheriv, createDecipheriv } from "node:crypto";
import { WebSocket } from "../bridge/node_modules/ws/wrapper.mjs";

const protocol="com.microsoft.minecraft.wsencrypt";
const packet=(requestId,messagePurpose,body)=>JSON.stringify({header:{requestId,messagePurpose,version:1},body});

for(const mode of ["encrypted","wrong-key","wrong-request","plaintext-after-handshake"]){
 test("Bedrock encrypted negotiation: "+mode,{timeout:15000},async t=>{
  const bridge=spawn(process.execPath,["bridge/local.mjs"],{stdio:["pipe","pipe","inherit"],windowsHide:true});
  t.after(()=>bridge.kill());
  const lines=createInterface({input:bridge.stdout});
  const output=[];
  lines.on("line",line=>output.push(JSON.parse(line)));
  async function wait(event){
   for(;;){
    const found=output.find(m=>m.event===event);
    if(found)return found;
    await once(lines,"line");
   }
  }
  await wait("idle");
  bridge.stdin.write(JSON.stringify({action:"copy"})+"\n");
  const peer=new WebSocket((await wait("copy")).text.split(" ")[1],protocol);
  t.after(()=>peer.terminate());
  let tx,rx;
  const later=[];
  peer.on("message",(bytes,binary)=>{
   if(!rx){
    assert.equal(peer.protocol,protocol);
    assert.equal(binary,false);
    const cmd=JSON.parse(bytes);
    const {requestId}=cmd.header;
    const match=/^\/enableencryption "([^"]+)" "([^"]+)"$/.exec(cmd.body.commandLine);
    assert.ok(match);
    const peerKey=createPublicKey({key:Buffer.from(match[1],"base64"),format:"der",type:"spki"});
    const {privateKey,publicKey}=generateKeyPairSync("ec",{namedCurve:"secp384r1"});
    const publicText=publicKey.export({format:"der",type:"spki"}).toString("base64");
    const shared=diffieHellman({privateKey,publicKey:peerKey});
    const key=createHash("sha256").update(Buffer.from(match[2],"base64")).update(shared.subarray(shared.findIndex(x=>x!==0))).digest();
    tx=createCipheriv("aes-256-cfb8",key,key.subarray(0,16));
    rx=createDecipheriv("aes-256-cfb8",key,key.subarray(0,16));
    peer.send(packet(mode==="wrong-request"?"unrelated":requestId,"ws:encrypt",{publicKey:publicText}));
    const second=mode==="wrong-key"?generateKeyPairSync("ec",{namedCurve:"secp384r1"}).publicKey.export({format:"der",type:"spki"}).toString("base64"):publicText;
    peer.send(packet(requestId,"commandResponse",{publicKey:second}));
    if(mode==="encrypted")peer.send(tx.update(packet("unsolicited","event",{})));
    if(mode==="plaintext-after-handshake")peer.send(packet("unsolicited","event",{}));
    return;
   }
   assert.equal(binary,true);
   const msg=JSON.parse(rx.update(bytes));
   later.push(msg.body.commandLine);
   peer.send(tx.update(packet(msg.header.requestId,"commandResponse",{statusCode:0})));
  });
  if(mode==="encrypted"){
   const m=await wait("ready");
   assert.equal(m.packVersion,"1.0.0");
   assert.equal(later[0],"list");
   assert.match(later[1],/^scriptevent pworldind:hello /);
  }else{
   await once(peer,"close");
   assert.deepEqual(later,[]);
   assert.ok(!output.some(m=>m.event==="ready"));
  }
 });
}
