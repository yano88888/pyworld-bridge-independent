
import test from "node:test";
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { createInterface } from "node:readline";
import { readFileSync } from "node:fs";
import { WebSocket } from "../bridge/node_modules/ws/wrapper.mjs";
import { createLab } from "../pack/scripts/runtime.js";
import { commandNames,parseWorldCommand } from "../pack/scripts/command_tools.js";

const permutations={resolve:id=>{
 if(id==="minecraft:not_a_block")throw Error("unknown ID");
 return {type:{id},getAllStates:()=>({})};
}};
const nap=ms=>new Promise(r=>setTimeout(r,ms));
function source(s){
 const proc=spawnSync("python",["-X","utf8","-B","-c","import compiler,json,sys;print(json.dumps(compiler.compile_script(sys.stdin.read()),ensure_ascii=True,separators=(',',':')))"],{input:s,encoding:"utf8"});
 if(proc.status!==0)throw Error(proc.stderr);
 return proc.stdout.trim();
}
function signal(){const hooks=[];return{subscribe:f=>hooks.push(f),emit:m=>hooks.forEach(f=>f(m))};}
function fake(){
 const lines=[],commands=[],effects=[],sounds=[],blocks=new Map(),mobs=[],counts=new Map(),ticks=[],boards=new Map();
 const signalNames=["playerSpawn","playerBreakBlock","playerPlaceBlock","playerInteractWithBlock","entityHealthChanged","itemUse","buttonPush","entityDie","playerInteractWithEntity","playerDimensionChange"];
 const d={id:"minecraft:overworld",spawnEntity:(id,p)=>mobs.push([id,p]),setWeather:(type,t)=>effects.push([type,t]),
  getBlock(point){
   const key=JSON.stringify(point), start=blocks.get(key)??"minecraft:air";
   return {get typeId(){return blocks.get(key)??start},get permutation(){const id=blocks.get(key)??start;return {type:{id},getAllStates:()=>({})}},
    setType:id=>blocks.set(key,id),setPermutation:p=>blocks.set(key,p.type.id)};
  }};
 const player={id:"qa",typeId:"minecraft:player",name:"QA",dimension:d,location:{x:0,y:64,z:0}, health:20,
  sendMessage:t=>lines.push(t),onScreenDisplay:{setTitle:t=>lines.push("title:"+t),setActionBar:t=>lines.push("bar:"+t),updateSubtitle:t=>lines.push("sub:"+t)},
  runCommand:c=>{commands.push(c);return{successCount:c==="say reject"?0:1};},addEffect:(...xs)=>effects.push(xs),playSound:(...xs)=>sounds.push(xs),
  getComponent(n){if(n==="minecraft:health")return{currentValue:this.health,effectiveMax:20,setCurrentValue:n=>{this.health=n;}};
   if(n==="minecraft:inventory")return{container:{size:3,getItem:i=>i===0?{typeId:"minecraft:apple",amount:3}:null}};},
  addTag:t=>counts.set(t,true),removeTag:t=>counts.delete(t),hasTag:t=>counts.has(t),removeEffect:t=>effects.push(["remove",t]),teleport:function(p){this.location=p;}
 };
 const obj=id=>boards.get(id);
 const world={getAllPlayers:()=>[player],getTimeOfDay:()=>ticks.at(-1)??6010,setTimeOfDay:t=>ticks.push(t),
  scoreboard:{getObjective:obj,addObjective:(id,displayName)=>{
   if(boards.has(id))throw Error("duplicate objective");
   const map=new Map(), key=a=>typeof a==="string"?a:a.id;
   const o={displayName,setScore:(a,b)=>map.set(key(a),b),getScore:a=>map.get(key(a)),hasParticipant:a=>map.has(key(a)),removeParticipant:a=>map.delete(key(a))};
   boards.set(id,o);return o;
  }},afterEvents:Object.fromEntries(signalNames.map(n=>[n,signal()]))};
 const hooks=[];
 const system={currentTick:0,afterEvents:{scriptEventReceive:signal()},runInterval:f=>hooks.push(f)};
 const tick=(n=1)=>{for(let i=0;i<n;i++){system.currentTick++;hooks.forEach(f=>f());}};
 return{world,system,player,lines,commands,effects,sounds,blocks,mobs,ticks,counts,tick};
}
function run(generator,limit=50000){for(let n=0;n<limit;n++)if(generator.next().done)return;throw Error("generator did not end");}
async function install(f,legacy=false){
 globalThis.__indMock={world:f.world,system:f.system,BlockPermutation:permutations,createLab};
 let s=readFileSync(new URL("../pack/scripts/main.js",import.meta.url),"utf8");
 s=s.replace(/^import .*?;\r?$/gm,"");
 if(legacy)s=s.replace("mark(ticket,54)","mark(ticket,52)").replace("+diagnosticStride*classifyError(error)","");
 const replacement="const {world,system,BlockPermutation,ItemStack,createLab}=globalThis.__indMock;\n";
 await import("data:text/javascript;base64,"+Buffer.from(replacement+s+"\n//"+Math.random()).toString("base64"));
}
test("compiler checks Python without executing imports or local code",()=>{
 for(const sample of ["import os\nos.getcwd()", "open('should-not-exist','w')", "from pyworld import __builtins__", "from pyworld import chat\nchat(data.__class__)", "from pyworld import on_event\n@on_event('interval',seconds=0)\ndef f():pass"]){
  assert.throws(()=>source(sample));
 }
});
test("Python variables, dict, lists, ranges, while, f-string, function returns and loop controls",()=>{
 const f=fake(),data=JSON.parse(source("from pyworld import chat\n"+
 "def score(items, n=1):\n    return items['base'] + n\n"+
 "x = {'base': 4}\nl = [0,1,2,3]\ni = 0\n"+
 "while i < len(l):\n    i += 1\n    if i == 1:\n        continue\n    if i > 3:\n        break\n    chat(f'{score(x, l[i-1])}')\n"+
 "for k in range(3,0,-1):\n    chat(str(k))\n"));
 run(createLab(f.world)(data,f.player).entry());
 assert.deepEqual(f.lines,["5","6","3","2","1"]);
});
test("game APIs apply allowed changes and callbacks in a simulated world",()=>{
 const f=fake(),data=JSON.parse(source("from pyworld import set_time, set_weather, set_health, apply_effect, set_actionbar, set_subtitle, play_sound, add_experience, add_tag, remove_tag, set_game_mode, set_difficulty, set_game_rule, run_command, fill_blocks, place_block, get_time, give_item, item_count, chat, on_event, remember_blocks, restore_blocks\n"+
 "set_time(14000)\nset_weather('rain', seconds=2)\nset_health(16)\napply_effect('speed',seconds=2,level=2)\nset_actionbar('a')\nset_subtitle('b')\nplay_sound('random.orb')\nadd_experience(3)\nadd_tag('accepted')\nadd_tag('temp')\nremove_tag('temp')\nset_game_mode('adventure')\nset_difficulty('normal')\nset_game_rule('showCoordinates', True)\nrun_command('/say hello')\n"+
 "remember_blocks('a')\nplace_block('minecraft:gold_block',x=1,y=0,z=0)\nrestore_blocks('a')\nfill_blocks('minecraft:stone',(0,64,0),(2,64,2))\ngive_item('minecraft:apple',2)\n"+
 "@on_event('item_use',item='minecraft:snowball')\ndef used():\n    chat(str(item_count('minecraft:apple')))\n    chat(str(get_time()))\n"));
 const lab=createLab(f.world)(data,f.player);
 run(lab.entry());run(lab.event("used"));
 assert.deepEqual(f.commands,["xp 3 @s","gamemode adventure @s","difficulty normal","gamerule showcoordinates true","say hello","fill 0 64 0 2 64 2 minecraft:stone","give @s minecraft:apple 2"]);
 assert.deepEqual(f.lines,["bar:a","sub:b","3","14000"]);
 assert.deepEqual(f.ticks,[14000]);assert.deepEqual([...f.blocks.values()],["minecraft:air"]);
 assert.deepEqual(f.effects,[["Rain",40],["speed",40,{amplifier:1}]]);
 assert.equal(f.player.health,16);assert.equal(f.sounds.length,1);assert.deepEqual([...f.counts.keys()],["accepted"]);
});
test("reject malformed and unsupported commands and bound loops",()=>{
 for(const expr of ["run_command('/execute as @e run stop')","run_command('op someone')","run_command('say x\\nsay y')","run_command('say reject')","fill_blocks('minecraft:stone',(0,64,0),(100,65,1000))","while True:\n    pass"]){
  const f=fake(),data=JSON.parse(source("from pyworld import run_command,fill_blocks\n"+expr));
  assert.throws(()=>run(createLab(f.world)(data,f.player).entry()));
 }
});
test("normal CPython script handles input and uses ordinary libraries independently",()=>{
 const p=spawnSync("python",["-B","-X","utf8","examples/python_basics.py"],{input:"QA\n",encoding:"utf8"});
 assert.equal(p.status,0,p.stderr);assert.match(p.stdout,/QAさんの合計: 6個/);
});
test("wire path: connect, no execution, cancel, execute once, then reuse", {timeout:16000}, async t=>{
 const f=fake();await install(f,true);
 const proc=spawn(process.execPath,["bridge/local.mjs"],{stdio:["pipe","pipe","pipe"]});
 t.after(()=>proc.kill());
 const events=[],stdout=createInterface({input:proc.stdout});let stderr="";
 proc.stderr.on("data",d=>stderr+=d);
 stdout.on("line",l=>events.push(JSON.parse(l)));
 const awaitEvent=async(name,i=0)=>{
  for(let j=0;j<350;j++){const e=events.slice(i).find(x=>x.event===name);if(e)return e;if(proc.exitCode!==null)break;await nap(25);}
  assert.fail("No "+name+" event: "+events.map(e=>e.event).join(",")+" "+stderr);
 };
 const send=(m)=>proc.stdin.write(JSON.stringify(m)+"\n");
 await awaitEvent("idle");send({action:"copy"});const address=(await awaitEvent("copy")).text.split(" ")[1];
 const sock=new WebSocket(address);t.after(()=>sock.terminate());
 sock.on("message",raw=>{
  const m=JSON.parse(raw.toString()), cmd=m.body.commandLine;
  let statusCode=0;
  if(cmd.startsWith("scriptevent ")){
   const [,id,...message]=cmd.split(" ");
   f.system.afterEvents.scriptEventReceive.emit({id,message:message.join(" "),sourceEntity:f.player});
  }else if(cmd.startsWith("scoreboard players test")){
   const [, , , ticket, obj, lower, upper]=cmd.split(" ");
   const score=f.world.scoreboard.getObjective(obj)?.getScore(ticket);
   statusCode=typeof score==="number"&&score>=Number(lower)&&score<=Number(upper)?0:1;
  }else if(cmd.startsWith("scoreboard players reset")){
   const [, , ,ticket,obj]=cmd.split(" ");f.world.scoreboard.getObjective(obj)?.removeParticipant(ticket);
  }else assert.fail("unexpected "+cmd);
  sock.send(JSON.stringify({header:{requestId:m.header.requestId,messagePurpose:"commandResponse"},body:{statusCode}}));
 });
 assert.equal((await awaitEvent("ready")).packVersion,"0.4.6");f.tick(100);assert.deepEqual(f.commands,[]);
 const payload=source("from pyworld import run_command\nrun_command('/title @s title Ready')\n");
 send({action:"stage",payload});await awaitEvent("armed");f.tick(20);assert.deepEqual(f.commands,[]);
 let i=events.length;send({action:"stop"});await awaitEvent("ready",i);f.tick(40);assert.deepEqual(f.commands,[]);
 i=events.length;send({action:"stage",payload});await awaitEvent("armed",i);
 send({action:"go"});await awaitEvent("running",i);f.tick(30);
 assert.deepEqual(f.commands,["title @s title Ready"]);
 assert.equal(sock.readyState,WebSocket.OPEN);
 i=events.length;
 send({action:"stage",payload:source("from pyworld import run_command\nrun_command('/invalid')\n")});
 await awaitEvent("armed",i);
 send({action:"go"});await awaitEvent("running",i);
 f.tick(20);
 assert.equal((await awaitEvent("runtime_error",i)).line,2);
 assert.ok(f.lines.some(line=>line.includes("2行")&&line.includes("run_command")));
 i=events.length;
 send({action:"stage",payload});await awaitEvent("armed",i);
 send({action:"go"});await awaitEvent("running",i);f.tick(20);
 assert.equal(f.commands.at(-1),"title @s title Ready");
 assert.equal(sock.readyState,WebSocket.OPEN);
 // Hold each line in-game to observe samples rather than fabricating editor events.
 i=events.length;
 const traceDemo="from pyworld import wait, chat\nif True:\n    wait(1)\nelse:\n    chat('untaken')\nchat('done')\n";
 send({action:"stage",payload:source(traceDemo)});await awaitEvent("armed",i);
 send({action:"go"});await awaitEvent("running",i);
 f.tick(3);
 assert.deepEqual(await awaitEvent("trace",i),{event:"trace",line:3,recent:false});
 assert.ok(!f.lines.includes("untaken"));
 i=events.length;
 f.tick(19);assert.ok(f.lines.includes("done"));
 assert.deepEqual(await awaitEvent("trace",i),{event:"trace",line:6,recent:true});
 i=events.length;
 f.tick(23);
 assert.deepEqual(await awaitEvent("trace",i),{event:"trace",line:0,recent:false});
 i=events.length;
 send({action:"trace_mode",enabled:false});
 assert.equal((await awaitEvent("trace",i)).line,0);
 i=events.length;
 send({action:"stage",payload:source(traceDemo)});await awaitEvent("armed",i);
 send({action:"go"});await awaitEvent("running",i);f.tick(3);
 await nap(500);assert.ok(!events.slice(i).some(e=>e.event==="trace"));
 send({action:"quit"});
});
test("night trial resets exact time on clearing and timeout",async()=>{
 for(const clear of [true,false]){
  const f=fake();await install(f);const payload=source(readFileSync("examples/night_trial.py","utf8"));
  const ticket="pw1234500000", s=(verb,body="")=>f.system.afterEvents.scriptEventReceive.emit({id:"pworldind:"+verb,message:ticket+body,sourceEntity:f.player});
  s("hello");s("open"," "+payload.length);
  for(let i=0;i<Math.ceil(payload.length/64);i++)s("part"," "+i+" "+Buffer.from(payload.slice(i*64,(i+1)*64)).toString("hex"));
  s("stage");s("go");f.tick(100);
  assert.deepEqual(f.ticks,[14000]);
  if(clear)f.world.afterEvents.entityDie.emit({deadEntity:{typeId:"minecraft:zombie",getComponent:()=>({hasTypeFamily:()=>true})},damageSource:{damagingEntity:f.player}});
  f.tick(clear?40:800);
  assert.deepEqual(f.ticks,[14000,6010]);
 }
});

async function rig(t,f,settings={}){
 await install(f,settings.legacy);
 const proc=spawn(process.execPath,["bridge/local.mjs"],{stdio:["pipe","pipe","pipe"]});
 t.after(()=>proc.kill());
 const events=[], issued=[], stream=createInterface({input:proc.stdout});
 stream.on("line",line=>events.push(JSON.parse(line)));
 const wait=async(match,start=0)=>{
  const check=typeof match==="string"?e=>e.event===match:match;
  for(let j=0;j<1200;j++){const found=events.slice(start).find(check);if(found)return found;if(proc.exitCode!==null)break;await nap(15);}
  assert.fail("No expected event. History: "+events.map(e=>e.event).join(","));
 };
 const send=(x)=>proc.stdin.write(JSON.stringify(x)+"\n");
 await wait("idle");
 const connect=async()=>{
  const n=events.length;send({action:"copy"});
  const addr=(await wait("copy",n)).text.split(" ")[1];
  assert.equal(new URL(addr).hostname,"127.0.0.1");
  const sock=new WebSocket(addr);t.after(()=>sock.terminate());
  sock.on("message",async raw=>{
   const req=JSON.parse(raw.toString()),cmd=req.body.commandLine;
   issued.push(cmd);
   if(settings.before&&(await settings.before(cmd,sock))===false)return;
   if(sock.readyState!==WebSocket.OPEN)return;
   let statusCode=0;
   if(cmd.startsWith("scriptevent ")){
    const [,id,...msg]=cmd.split(" ");
    f.system.afterEvents.scriptEventReceive.emit({id,message:msg.join(" "),sourceEntity:f.player});
   }else if(cmd.startsWith("scoreboard players test")){
    const [,,,ticket,objective,lo,hi]=cmd.split(" ");
    const value=f.world.scoreboard.getObjective(objective)?.getScore(ticket);
    statusCode=typeof value==="number"&&value>=Number(lo)&&value<=Number(hi)?0:1;
   }else if(cmd.startsWith("scoreboard players reset")){
    const [,,,ticket,objective]=cmd.split(" ");
    f.world.scoreboard.getObjective(objective)?.removeParticipant(ticket);
   }else assert.fail("unexpected wire command");
   sock.send(JSON.stringify({header:{requestId:req.header.requestId,messagePurpose:"commandResponse"},body:{statusCode}}));
  });
  if(!settings.manualReady)await wait("ready",n);
  return sock;
 };
 return{send,wait,connect,events,issued,proc};
}

function nearLimit(){
 return source("from pyworld import chat\n"+Array.from({length:34},(_,n)=>"chat("+JSON.stringify(String(n).padEnd(990,"q"))+")").join("\n"));
}
test("near-limit text transfers intact in hundreds of commands, never runs while armed",{timeout:18000},async t=>{
 const f=fake(),h=await rig(t,f);await h.connect();
 const data=nearLimit();
 assert.ok(data.length>33000&&data.length<36000);
 h.send({action:"stage",payload:data});
 await h.wait("armed");f.tick(50);assert.deepEqual(f.lines,[]);
 const chunks=h.issued.filter(c=>c.startsWith("scriptevent pworldind:part "));
 assert.equal(chunks.length,Math.ceil(data.length/64));assert.ok(chunks.every(c=>c.length<240));
 h.send({action:"go"});await h.wait("running");f.tick(120);
 assert.equal(f.lines.length,34);
 for(let n=0;n<34;n++)assert.equal(f.lines[n],String(n).padEnd(990,"q"));
 h.send({action:"quit"});
});
test("stop during a long transfer cancels it without disconnect and a later stage works",{timeout:18000},async t=>{
 const f=fake(),h=await rig(t,f,{before:async cmd=>{if(cmd.startsWith("scriptevent pworldind:part "))await nap(4);}});const sock=await h.connect();
 const before=h.events.length;
 h.send({action:"stage",payload:nearLimit()});
 await h.wait(e=>e.event==="sending"&&e.current>0,before);
 h.send({action:"stop"});
 await h.wait("ready",before);
 assert.equal(sock.readyState,WebSocket.OPEN);f.tick(50);
 assert.ok(!h.events.slice(before).some(e=>e.event==="armed"));
 assert.deepEqual(f.lines,[]);
 const next=h.events.length;h.send({action:"stage",payload:source("from pyworld import chat\nchat('next')")});
 await h.wait("armed",next);h.send({action:"go"});await h.wait("running",next);f.tick(30);
 assert.deepEqual(f.lines,["next"]);
 h.send({action:"quit"});
});
test("disconnect while armed, reconnect and run only the new program",{timeout:18000},async t=>{
 const f=fake(),h=await rig(t,f);const first=await h.connect();
 h.send({action:"stage",payload:source("from pyworld import chat\nchat('OLD')")});
 await h.wait("armed");
 let start=h.events.length;first.terminate();await h.wait("idle",start);
 const second=await h.connect();f.tick(100);assert.deepEqual(f.lines,[]);
 start=h.events.length;h.send({action:"stage",payload:source("from pyworld import chat\nchat('NEW')")});
 await h.wait("armed",start);h.send({action:"go"});await h.wait("running",start);f.tick(100);
 assert.equal(second.readyState,WebSocket.OPEN);assert.deepEqual(f.lines,["NEW"]);
 h.send({action:"quit"});
});
test("disconnect from running interval stops old jobs on reconnect",{timeout:18000},async t=>{
 const f=fake(),h=await rig(t,f);const first=await h.connect();
 h.send({action:"stage",payload:source("from pyworld import chat,on_event\n@on_event('interval',seconds=0.05)\ndef loop(): chat('OLD')")});
 await h.wait("armed");h.send({action:"go"});await h.wait("running");
 f.tick(20);assert.ok(f.lines.length>1);
 const start=h.events.length;first.terminate();await h.wait("idle",start);
 await h.connect();const before=f.lines.length;f.tick(65);
 assert.equal(f.lines.length,before);
 h.send({action:"quit"});
});
test("connection expiry drops active intervals without any new connection",async()=>{
 const f=fake();await install(f);const data=source("from pyworld import chat,on_event\n@on_event('interval',seconds=0.05)\ndef loop(): chat('tick')");
 const prior=Date.now;let clock=100000;Date.now=()=>clock;
 try{
  const key="pw1234501234";
  const send=(verb,tail="")=>f.system.afterEvents.scriptEventReceive.emit({id:"pworldind:"+verb,message:key+tail,sourceEntity:f.player});
  send("hello");send("open"," "+data.length);
  for(let i=0;i<Math.ceil(data.length/64);i++)send("part"," "+i+" "+Buffer.from(data.slice(i*64,(i+1)*64)).toString("hex"));
  send("stage");send("go");f.tick(25);assert.ok(f.lines.length>1);
  const before=f.lines.length;clock+=21000;f.tick(65);assert.equal(f.lines.length,before);
 }finally{Date.now=prior;}
});
test("size ceiling is checked in Python before anything can be sent",()=>{
 const long="from pyworld import chat\n"+Array.from({length:40},()=> "chat("+JSON.stringify("あ".repeat(150))+")").join("\n");
 assert.throws(()=>source(long),/36 KB/);
});

test("wire loss midway through a long upload never leaves runnable partial code",{timeout:18000},async t=>{
 const f=fake();let cut=true,lines=0;
 const h=await rig(t,f,{before:(cmd,sock)=>{
  if(cut&&cmd.startsWith("scriptevent pworldind:part ")&&++lines===8){cut=false;sock.terminate();}
 }});
 await h.connect();const first=h.events.length;
 h.send({action:"stage",payload:nearLimit()});
 await h.wait("idle",first);
 assert.ok(!h.events.slice(first).some(e=>e.event==="armed"));f.tick(100);assert.deepEqual(f.lines,[]);
 await h.connect();const next=h.events.length;
 h.send({action:"stage",payload:source("from pyworld import chat\nchat('after cut')")});
 await h.wait("armed",next);h.send({action:"go"});await h.wait("running",next);f.tick(30);
 assert.deepEqual(f.lines,["after cut"]);h.send({action:"quit"});
});

test("block observer keeps type, placement counts, and event coordinates even after the block changes",async()=>{
 const f=fake();await install(f);
 const data=source(readFileSync("examples/block_observer.py","utf8")), key="pw0000012154";
 const script=(verb,args="")=>f.system.afterEvents.scriptEventReceive.emit({id:"pworldind:"+verb,message:key+args,sourceEntity:f.player});
 script("hello");script("open"," "+data.length);
 for(let i=0;i<Math.ceil(data.length/64);i++)script("part"," "+i+" "+Buffer.from(data.slice(i*64,(i+1)*64)).toString("hex"));
 script("stage");script("go");
 const block={location:{x:2,y:65,z:4},dimension:f.player.dimension,typeId:"minecraft:stone"};
 f.world.afterEvents.playerPlaceBlock.emit({player:f.player,block});
 f.world.afterEvents.playerPlaceBlock.emit({player:f.player,block});
 f.world.afterEvents.playerInteractWithBlock.emit({player:f.player,block,isFirstEvent:false});
 f.world.afterEvents.playerInteractWithBlock.emit({player:f.player,block,isFirstEvent:true});
 block.typeId="minecraft:air";block.location.x=99;
 f.tick(120);
 assert.deepEqual(f.lines,["bar:minecraft:stone: 1個目","bar:minecraft:stone: 2個目","minecraft:stone @ 2, 65, 4","1. minecraft:stone: 2個"]);
});
test("block filters use the broken permutation, not resulting air, and item and damage data reach Python",async()=>{
 const f=fake();await install(f);
 const data=source("from pyworld import chat,on_event,event_data\n"+
 "@on_event('break',block='minecraft:stone')\ndef broke(): chat(event_data()['block'])\n"+
 "@on_event('place',block='minecraft:glass')\ndef put(): chat(f'place:{event_data()[\"x\"]}')\n"+
 "@on_event('interact_block')\ndef sense(): chat(event_data().get('item','none'))\n"+
 "@on_event('hurt')\ndef hurt(): chat(str(event_data()['damage']))\n");
 const key="pw0000012159",send=(verb,x="")=>f.system.afterEvents.scriptEventReceive.emit({id:"pworldind:"+verb,message:key+x,sourceEntity:f.player});
 send("hello");send("open"," "+data.length);
 for(let i=0;i<Math.ceil(data.length/64);i++)send("part"," "+i+" "+Buffer.from(data.slice(i*64,(i+1)*64)).toString("hex"));
 send("stage");send("go");
 const player=f.player, block={location:{x:7,y:64,z:0}, typeId:"minecraft:air",dimension:player.dimension};
 f.world.afterEvents.playerBreakBlock.emit({player,block,brokenBlockPermutation:{type:{id:"minecraft:glass"}}});
 f.world.afterEvents.playerBreakBlock.emit({player,block,brokenBlockPermutation:{type:{id:"minecraft:stone"}}});
 f.world.afterEvents.playerPlaceBlock.emit({player,block:{...block,typeId:"minecraft:glass"}});
 f.world.afterEvents.playerInteractWithBlock.emit({player,block,isFirstEvent:true,beforeItemStack:{typeId:"minecraft:stick"}});
 f.world.afterEvents.entityHealthChanged.emit({entity:player,oldValue:20,newValue:16});
 f.tick(100);
 assert.deepEqual(f.lines,["minecraft:stone","place:7","minecraft:stick","4"]);
});
test("new Python collection syntax and three helpers work with lists and dictionaries",()=>{
 const f=fake(),data=JSON.parse(source("from pyworld import chat\n"+
 "scores = {'gold': 2}\nscores['gold'] += 3\nscores['stone'] = scores.get('stone', 1)\n"+
 "values = [5, 2]\nvalues.append(1)\nchat(str(values.pop()))\nfor idx, n in enumerate(sorted(values, reverse=True), 1):\n    chat(f'{idx}:{n}')\n"+
 "chat(str(sum(scores.values())))\nfor k, v in scores.items():\n    chat(f'{k}={v}')\n"));
 run(createLab(f.world)(data,f.player).entry());
 assert.deepEqual(f.lines,["1","1:5","2:2","6","gold=5","stone=1"]);
});
test("sensors and healing use the actual selected player's data",()=>{
 const f=fake();f.player.health=12;
 f.player.dimension.getEntities=(q)=>{
  assert.equal(q.maxDistance,8);assert.equal(q.type,"minecraft:zombie");
  return [{typeId:"minecraft:zombie"},{typeId:"minecraft:player"}];
 };
 const get=f.player.dimension.getBlock;
 f.player.dimension.getBlock=p=>p.x===100?undefined:get(p);
 const data=JSON.parse(source("from pyworld import chat,get_position,get_dimension,has_tag,block_at,heal,clear_effect,count_mobs,add_tag\n"+
 "chat(str(get_position()))\nchat(get_dimension())\nadd_tag('qa')\nchat(str(has_tag('qa')))\n"+
 "chat(str(block_at()))\nchat(str(block_at(x=100,coordinates='absolute')))\nchat(str(count_mobs('minecraft:zombie')))\nheal(5)\nclear_effect('speed')\n"));
 run(createLab(f.world)(data,f.player).entry());
 assert.deepEqual(f.lines,["[0, 64, 0]","minecraft:overworld","True","minecraft:air","None","1"]);
 assert.equal(f.player.health,17);assert.deepEqual(f.effects,[["remove","speed"]]);
});
test("additional game commands still refuse unlisted command categories",()=>{
 const f=fake(), data=JSON.parse(source("from pyworld import run_command\nrun_command('/testforblock ~ ~-1 ~ minecraft:stone')\nrun_command('/tag @s add ready')"));
 run(createLab(f.world)(data,f.player).entry());
 assert.deepEqual(f.commands,["testforblock ~ ~-1 ~ minecraft:stone","tag @s add ready"]);
 assert.throws(()=>run(createLab(f.world)(JSON.parse(source("from pyworld import run_command\nrun_command('/reloadconfig')")),f.player).entry()),/サーバー管理/);
});
test("bridge reports an old pack without falsely marking the socket disconnected",{timeout:12000},async t=>{
 const proc=spawn(process.execPath,["bridge/local.mjs"],{stdio:["pipe","pipe","pipe"]});t.after(()=>proc.kill());
 const events=[], readline=createInterface({input:proc.stdout});
 readline.on("line",l=>events.push(JSON.parse(l)));
 const wait=async(kind)=>{for(let i=0;i<300;i++){const x=events.find(e=>e.event===kind);if(x)return x;await nap(15);}assert.fail("missing "+kind);};
 await wait("idle");proc.stdin.write('{"action":"copy"}\n');
 const w=new WebSocket((await wait("copy")).text.split(" ")[1]);t.after(()=>w.terminate());
 const calls=[];w.on("message",b=>{
  const m=JSON.parse(b.toString()), cmd=m.body.commandLine;calls.push(cmd);
  const code=/ (47 47|48 48|49 49|50 50|51 51|52 52|53 53|54 54)$/.test(cmd)?1:0;
  w.send(JSON.stringify({header:{requestId:m.header.requestId,messagePurpose:"commandResponse"},body:{statusCode:code}}));
 });
 assert.equal((await wait("waiting")).reason,"old_pack");
 assert.equal(w.readyState,WebSocket.OPEN);
 assert.ok(!events.some(e=>e.event==="ready"));
 assert.ok(!calls.some(c=>c.includes("pworldind:stage")||c.includes("pworldind:go")));
 proc.stdin.write('{"action":"quit"}\n');
});

function sample(name){
 return JSON.parse(source(readFileSync(new URL("../examples/"+name+".py",import.meta.url),"utf8")));
}
function blockKey(x,y,z){return JSON.stringify({x,y,z});}
test("all Minecraft examples compile; old external import is no longer accepted",()=>{
 for(const n of ["command_countdown","night_trial","block_observer","checkpoint_race","garden_pavilion"])assert.equal(sample(n).version,1);
 assert.throws(()=>source("from minecraft_lms import chat"));
});
test("pavilion builds the complete seven layers, then undoes while preserving later edits",()=>{
 const f=fake(),lab=createLab(f.world,permutations)(sample("garden_pavilion"),f.player);
 run(lab.entry());run(lab.event("build_pavilion"));
 assert.equal(f.blocks.size,144);
 assert.equal(f.blocks.get(blockKey(0,68,7)),"minecraft:glowstone");
 assert.equal(f.blocks.get(blockKey(-2,66,5)),"minecraft:stripped_oak_log");
 assert.equal(f.blocks.has(blockKey(0,65,7)),false);
 f.blocks.set(blockKey(-3,64,4),"minecraft:diamond_block");
 run(lab.event("remove_pavilion"));
 assert.deepEqual([...f.blocks.values()].filter(v=>v!=="minecraft:air"),["minecraft:diamond_block"]);
 assert.match(f.lines.at(-1),/別の変更/);
});
test("build preflight blocks overwriting and invalid shapes without any partial writes",()=>{
 for(const [suffix,error] of [
  ["[[\"AA\"]],{\"A\":\"minecraft:stone\"},replace=False",/既存ブロック/],
  ["[[\"AA\",\"A\"]],{\"A\":\"minecraft:stone\"}",/各行/],
  ["[[\"AX\"]],{\"A\":\"minecraft:stone\"}",/材料辞書にない/],
  ["[[\"AA\"]],{\"A\":\"minecraft:not_a_block\"}",/unknown ID/],
  ["[[\"AA\"]],{\"A\":\"minecraft:stone\"},rotation=45",/回転/]
 ]){
  const f=fake();f.blocks.set(blockKey(1,64,3),"minecraft:chest");
  const data=JSON.parse(source("build_blueprint("+suffix+")"));
  assert.throws(()=>run(createLab(f.world,permutations)(data,f.player).entry()),error);
  assert.deepEqual([...f.blocks.values()],["minecraft:chest"]);
 }
});
test("blueprint transform, fractional player position, and relative fill",()=>{
 const f=fake();f.player.location={x:-0.1,y:64.5,z:-0.1};
 const data=JSON.parse(source("build_blueprint([['AB','.A']],{'A':'minecraft:stone','B':'minecraft:gold_block'},rotation=90,mirror=True)\nfill_blocks('minecraft:glass',[0,0,0],[1,0,0],coordinates='relative')"));
 run(createLab(f.world,permutations)(data,f.player).entry());
 assert.equal(f.blocks.get(blockKey(-1,64,3)),"minecraft:stone");
 assert.equal(f.blocks.get(blockKey(-1,64,2)),"minecraft:gold_block");
 assert.equal(f.blocks.get(blockKey(-2,64,2)),"minecraft:stone");
 assert.deepEqual(f.commands,["fill -1 64 -1 0 64 -1 minecraft:glass"]);
});
test("build caps volume before mutation and spreads a 1024-block build over ticks",()=>{
 const f=fake();
 const tooLarge=JSON.parse(source("rows=[]\nfor i in range(32):\n    rows.append('AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')\nbuild_blueprint([rows,rows,rows,rows,rows],{'A':'minecraft:stone'})"));
 assert.throws(()=>run(createLab(f.world,permutations)(tooLarge,f.player).entry()),/4096/);
 assert.equal(f.blocks.size,0);
 const ok=JSON.parse(source("rows=[]\nfor i in range(32):\n    rows.append('AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')\nbuild_blueprint([rows],{'A':'minecraft:stone'})"));
 const iterator=createLab(f.world,permutations)(ok,f.player).entry();
 let previous=0, yields=0;
 for(let i=0;i<300;i++){
  const step=iterator.next();
  assert.ok(f.blocks.size-previous<=24);
  previous=f.blocks.size;
  if(step.done)break;
  if(step.value===1)yields++;
 }
 assert.equal(f.blocks.size,1024);assert.ok(yields>=80);
});
test("race rejects skipped gates, supports replay, timeout and restores original floor",()=>{
 const f=fake(),lab=createLab(f.world,permutations)(sample("checkpoint_race"),f.player,()=>f.system.currentTick);
 f.blocks.set(blockKey(0,63,3),"minecraft:grass_block");
 run(lab.entry());run(lab.event("setup_course"));
 assert.equal(f.blocks.size,36);
 function at(x,z,t){f.system.currentTick=t;f.player.location={x,y:64,z};run(lab.event("race_loop"));}
 at(0,3,10);at(0,15,20);assert.ok(!f.lines.some(v=>v.includes("ゴール！")));
 at(5,5,30);at(-5,10,40);at(0,15,50);
 assert.ok(f.lines.includes("今回 2秒 / ベスト 2秒"));
 at(0,15,52);at(0,3,60);at(5,5,80);at(-5,10,90);at(0,15,140);
 assert.ok(f.lines.includes("今回 4秒 / ベスト 2秒"));
 at(0,15,142);at(0,3,150);at(5,5,651);assert.ok(f.lines.includes("title:時間切れ"));
 at(5,5,652);at(0,3,653);at(5,5,655);at(-5,10,658);at(0,15,660);
 assert.ok(f.lines.includes("今回 0.35秒 / ベスト 0.35秒"));
 run(lab.event("clean_up"));assert.deepEqual([...f.blocks.values()].filter(v=>v!=="minecraft:air"),["minecraft:grass_block"]);
});
test("timer and deterministic random bounds, never reading runtime wall clock",()=>{
 const f=fake(),data=JSON.parse(source("chat(str(game_tick()))\nchat(str(random_int(7,7)))\nchat(str(in_region([1,65,1],[-1,64,-1])))"));
 run(createLab(f.world,permutations)(data,f.player,()=>327).entry());
 assert.deepEqual(f.lines,["327","7","True"]);
});

test("slow interval does not create a burst of old timer callbacks or block a player event afterward",async()=>{
 const f=fake();await install(f);
 const payload=source("from pyworld import chat,on_event,wait\n@on_event('interval',seconds=0.1)\ndef clock():\n    chat('begin')\n    wait(1)\n    chat('end')\n@on_event('item_use')\ndef item():\n    chat('item')\n");
 const ticket="pw1234567890";
 const emit=(verb,message="")=>f.system.afterEvents.scriptEventReceive.emit({id:"pworldind:"+verb,message:ticket+message,sourceEntity:f.player});
 emit("hello");emit("open"," "+payload.length);
 for(let i=0,n=0;i<payload.length;i+=64,n++)emit("part"," "+n+" "+Buffer.from(payload.slice(i,i+64)).toString("hex"));
 emit("stage");emit("go");f.tick(8);
 f.world.afterEvents.itemUse.emit({source:f.player,itemStack:{typeId:"minecraft:snowball"}});
 f.tick(18);
 assert.ok(f.lines.includes("item"));
 assert.equal(f.lines.filter(x=>x==="begin").length<=2,true);
 assert.equal(f.lines.filter(x=>x==="end").length,1);
});

test("same connection keeps undo after Stop and a new program; new connection does not",async()=>{
 const f=fake();await install(f);
 const ticket="pw1234567890";
 const emit=(verb,message="")=>f.system.afterEvents.scriptEventReceive.emit({id:"pworldind:"+verb,message:ticket+message,sourceEntity:f.player});
 function send(text){
  const payload=source(text);
  emit("open"," "+payload.length);
  for(let i=0,n=0;i<payload.length;i+=64,n++)emit("part"," "+n+" "+Buffer.from(payload.slice(i,i+64)).toString("hex"));
  emit("stage");emit("go");f.tick(10);
 }
 const create="remember_blocks('demo')\nbuild_blueprint([['A']],{'A':'minecraft:stone'})";
 emit("hello");send(create);
 assert.equal(f.blocks.get(blockKey(0,64,3)),"minecraft:stone");
 emit("stop");send("chat(str(list_builds()))\nrestore_blocks('demo')");
 assert.ok(f.lines.includes("[demo]"));
 assert.equal(f.blocks.get(blockKey(0,64,3)),"minecraft:air");
 send(create);emit("hello");send("chat(str(list_builds()))");
 assert.equal(f.lines.at(-1),"[]");
 assert.equal(f.blocks.get(blockKey(0,64,3)),"minecraft:stone");
});

test("line and each 3D shape use inclusive integer positions; direction does not affect the line",()=>{
 const sets=new Map();
 for(const [shape,a,b,expected] of [
  ["line",[0,64,0],[4,66,2],5],["line",[4,66,2],[0,64,0],5],
  ["box",[0,64,0],[2,66,2],27],["frame",[2,66,2],[0,64,0],20],
  ["shell",[0,64,0],[2,66,2],26],["cylinder",[0,64,0],[4,65,4],42],
  ["tube",[0,64,0],[4,65,4],24],["cylinder",[0,64,0],[0,65,0],2],
 ]){
  const f=fake(),data=JSON.parse(source("build_shape('"+shape+"','minecraft:stone',"+JSON.stringify(a)+","+JSON.stringify(b)+",coordinates='absolute')"));
  run(createLab(f.world,permutations)(data,f.player).entry());
  assert.equal(f.blocks.size,expected,shape);
  const keys=[...f.blocks.keys()].sort();
  if(shape==="line"&&sets.has(shape))assert.deepEqual(keys,sets.get(shape));
  sets.set(shape,keys);
  if(shape==="tube")assert.ok(!f.blocks.has(blockKey(2,64,2)));
 }
});
test("shape validation and safe preflight leave obstructed or out-of-range projects untouched",()=>{
 for(const [cmd,error] of [
  ["build_shape('box','minecraft:stone',[0,0,3],[1,1,4],replace=False)",/既存ブロック/],
  ["build_shape('shell','minecraft:stone',[0,0,0],[40,40,40])",/32768/],
  ["build_shape('line','minecraft:stone',[0,0,0],[4096,0,0])",/4096/],
  ["build_shape('sphere','minecraft:stone',[0,0,0],[1,1,1])",/指定値/]
 ]){
  const f=fake(); f.blocks.set(blockKey(1,65,4),"minecraft:diamond_block");
  assert.throws(()=>run(createLab(f.world,permutations)(JSON.parse(source(cmd)),f.player).entry()),error);
  assert.deepEqual([...f.blocks.values()],["minecraft:diamond_block"]);
 }
});
test("region watcher has no initial false event, debounces dwell, and leaves on dimension change",()=>{
 const f=fake(),code=JSON.parse(source("watch_region('zone',[0,64,0],[2,65,2])\nwatch_region('offset',[0,0,5],[1,1,6],coordinates='relative')"));
 const lab=createLab(f.world,permutations)(code,f.player);
 run(lab.entry());assert.deepEqual(lab.pollRegions(),[]);
 f.player.location={x:2.99,y:65.9,z:2.9};assert.deepEqual(lab.pollRegions(),[]);
 f.player.location.x=3;assert.match(lab.pollRegions()[0].kind,/leave_region/);assert.deepEqual(lab.pollRegions(),[]);
 f.player.location={x:0,y:64,z:5};assert.equal(lab.pollRegions()[0].region,"offset");
 f.player.dimension.id="minecraft:nether";
 const gone=lab.pollRegions()[0];assert.equal(gone.kind,"leave_region");assert.equal(gone.region_dimension,"minecraft:overworld");
 f.player.dimension.id="minecraft:overworld";assert.equal(lab.pollRegions()[0].kind,"enter_region");
});
function stageFixture(f,payload){
 const key="pw0000012345";
 const emit=(id,message="")=>f.system.afterEvents.scriptEventReceive.emit({id:"pworldind:"+id,message:key+message,sourceEntity:f.player});
 emit("hello");emit("open"," "+payload.length);
 for(let i=0,n=0;i<payload.length;i+=64,n++)emit("part"," "+n+" "+Buffer.from(payload.slice(i,i+64)).toString("hex"));
 emit("stage");emit("go");return emit;
}
test("shipped treasure-room program rejects premature exit, collects two keys once, opens and restores",async()=>{
 const f=fake();await install(f);
 f.blocks.set(blockKey(-4,63,6),"minecraft:grass_block");
 stageFixture(f,source(readFileSync(new URL("../examples/treasure_room.py",import.meta.url),"utf8")));
 f.tick(40);assert.equal(f.blocks.get(blockKey(0,65,11)),"minecraft:iron_block");
 function go(x,z){f.player.location={x,y:64,z};f.tick(10);}
 go(0,15);assert.ok(f.lines.includes("鍵が二つ必要です。青と赤の床を探してください。"));
 go(-4,6);go(0,8);go(-4,6);go(4,6);
 assert.equal(f.lines.filter(x=>x==="blueの鍵を入手").length,1);
 assert.equal(f.blocks.get(blockKey(0,65,11)),"minecraft:air");
 go(0,15);go(0,14);assert.equal(f.lines.filter(x=>x==="title:宝物庫クリア！").length,1);
 f.world.afterEvents.itemUse.emit({source:f.player,itemStack:{typeId:"minecraft:snowball"}});
 f.tick(20);assert.deepEqual([...f.blocks.values()].filter(v=>v!=="minecraft:air"),["minecraft:grass_block"]);
});
test("round tower sample has hollow interior, roof and flag; cleanup restores the site",()=>{
 const f=fake(),lab=createLab(f.world,permutations)(sample("round_tower"),f.player);
 run(lab.entry());run(lab.event("build_tower"));
 assert.equal(f.blocks.get(blockKey(0,64,9)),"minecraft:stone_bricks");
 assert.equal(f.blocks.has(blockKey(0,67,9)),false);
 assert.equal(f.blocks.get(blockKey(0,71,9)),"minecraft:oak_planks");
 assert.equal(f.blocks.get(blockKey(3,76,9)),"minecraft:yellow_wool");
 run(lab.event("clear_tower"));assert.ok([...f.blocks.values()].every(v=>v==="minecraft:air"));
});
test("round tower overwrites its footprint only and snowball restores the original blocks",()=>{
 const f=fake(), records=new Map(), lab=createLab(f.world,permutations)(sample("round_tower"),f.player,()=>0,records);
 const inside=blockKey(0,64,9), outside=blockKey(-4,64,5);
 f.blocks.set(inside,"minecraft:grass_block");f.blocks.set(outside,"minecraft:diamond_block");
 run(lab.entry());run(lab.event("build_tower"));
 assert.match(f.lines.at(-1),/見張り台が完成/);
 assert.equal(f.blocks.get(inside),"minecraft:stone_bricks");
 assert.equal(f.blocks.get(outside),"minecraft:diamond_block");
 run(lab.event("clear_tower"));assert.equal(records.size,0);
 assert.equal(f.blocks.get(inside),"minecraft:grass_block");
 assert.equal(f.blocks.get(outside),"minecraft:diamond_block");
});
test("shape and blueprint overwrite by default but leave non-target cells intact",()=>{
 const f=fake(), lab=createLab(f.world,permutations)(JSON.parse(source(
  "build_shape('line','minecraft:stone',[0,0,3],[0,0,3])\n"+
  "build_blueprint([['.A']],{'A':'minecraft:gold_block'})"
 )),f.player);
 const first=blockKey(0,64,3),second=blockKey(1,64,3),outside=blockKey(2,64,3);
 for(const key of [first,second,outside])f.blocks.set(key,"minecraft:dirt");
 run(lab.entry());
 assert.deepEqual([first,second,outside].map(k=>f.blocks.get(k)),
  ["minecraft:stone","minecraft:gold_block","minecraft:dirt"]);
});
test("round tower offers snowball recovery for an existing record without overwriting it",()=>{
 const f=fake(), previous=new Map(), records=new Map([["tower",previous]]);
 const lab=createLab(f.world,permutations)(sample("round_tower"),f.player,()=>0,records);
 run(lab.entry());run(lab.event("build_tower"));
 assert.match(f.lines.at(-1),/前回の見張り台の記録/);
 assert.equal(records.get("tower"),previous);assert.equal(f.blocks.size,0);
 run(lab.event("clear_tower"));assert.equal(records.size,0);
 run(lab.event("build_tower"));assert.match(f.lines.at(-1),/見張り台が完成/);
});
test("respawn is distinct from initial spawn and does not dispatch to another player",async()=>{
 const f=fake();await install(f);
 stageFixture(f,source("@on_event('join')\ndef joined():\n    chat('join')\n@on_event('respawn')\ndef revived():\n    chat('respawn')"));
 f.tick(3); f.world.afterEvents.playerSpawn.emit({player:f.player,initialSpawn:true});f.tick(2);
 f.world.afterEvents.playerSpawn.emit({player:{...f.player,id:"other"},initialSpawn:false});f.tick(2);
 f.world.afterEvents.playerSpawn.emit({player:f.player,initialSpawn:false});f.tick(2);
 assert.deepEqual(f.lines,["join","respawn"]);
});

test("game command catalog is sorted, unique, broad, and manual game functions are available",()=>{
 assert.deepEqual(commandNames,[...new Set(commandNames)].sort());
 assert.equal(commandNames.length,71);assert.ok(commandNames.includes('weather'));
 for(const cmd of commandNames){if(cmd!=="execute"&&cmd!=="scriptevent")assert.equal(parseWorldCommand("/"+cmd),cmd);}
 for(const cmd of [
  "scoreboard players add @s points 1","structure load demo:pool ~ ~ ~","camera @s clear","give @s apple 3",
  "function adventure/next_stage","schedule on_area_loaded add tickingarea arena adventure/start",
  "scriptevent demo:doors open","execute positioned ~ ~1 ~ if block ~ ~-1 ~ minecraft:stone [\"stone_type\"=\"stone\"] run setblock ~ ~ ~ air",
  "execute as @a[tag=\"run now\"] at @s run execute if score run demo matches 1.. run say done",
  "execute if entity @e[type=zombie]","execute if blocks 0 0 0 4 4 4 0 5 0 all run say match",
  "tellraw @a {\"rawtext\":[{\"text\":\"quote: \\\"run\\\"\"}]}",
 ])assert.equal(parseWorldCommand(cmd),cmd);
});
test("protected and nested management commands are not forwarded",()=>{
 for(const cmd of [
  "stop","op player","wsserver localhost","transfer example","reload","deop player","log hidden",
  "execute as @s run execute if entity @s run stop","execute as run run stop","execute as @s run /wsserver localhost",
  "scriptevent pworldind:hello hi","scriptevent \"pworldind:stop\" hi",
  "scoreboard objectives remove pworld_ind","scoreboard players reset *","execute run scoreboard players reset *",
  "execute if score x a = y b run scoreboard players set x PWorld_Ind 44",
  "execute at @s nonsense stop","tellraw @s [","foobar @s",
 ])assert.throws(()=>parseWorldCommand(cmd),undefined,cmd);
});
test("command counts and recoverable error details reach Python while blocked commands do not",()=>{
 const f=fake();
 f.player.runCommand=c=>{f.commands.push(c);if(c==="locate structure fake")throw Error("not found");return {successCount:c==="testfor @e[tag=none]"?0:3};};
 const data=JSON.parse(source("chat(str(run_command('list')))\ns=try_command('testfor @e[tag=none]')\nchat(str(s['ok']))\ns=try_command('locate structure fake')\nchat(s['error'])\nchat(str('camera' in command_names()))"));
 run(createLab(f.world)(data,f.player).entry());
 assert.deepEqual(f.lines,["3","False","not found","True"]);
 assert.deepEqual(f.commands,["list","testfor @e[tag=none]","locate structure fake"]);
 const bad=JSON.parse(source("try_command('op self')"));
 assert.throws(()=>run(createLab(f.world)(bad,f.player).entry()),/サーバー管理/);
 assert.equal(f.commands.length,3);
});
test("script API reads and changes data through public interfaces; block writes use named states",()=>{
 const f=fake(),saved=new Map(),natives=[];
 const p=f.player,d=p.dimension;
 f.world.getDynamicProperty=id=>saved.get(id);
 f.world.setDynamicProperty=(id,v)=>v===undefined?saved.delete(id):saved.set(id,v);
 f.world.getDynamicPropertyIds=()=>[...saved.keys()];
 f.world.getAbsoluteTime=()=>72001;
 d.getEntities=()=>[p];
 d.getWeather=()=>"Rain";
 d.spawnParticle=(type,loc)=>natives.push([type,loc]);
 p.getRotation=()=>({x:15,y:45});
 p.getEffects=()=>[{typeId:"speed",amplifier:2,duration:300}];
 p.applyImpulse=v=>natives.push(v);
 p.getBlockFromViewDirection=()=>({face:"Up",block:{typeId:"minecraft:stone",location:{x:2,y:63,z:1}}});
 const statePerm={resolve:(type,states)=>{natives.push(states);return {type:{id:type},getAllStates:()=>states};}};
 const program=JSON.parse(source([
  "chat(str(script_api('world.absolute_time')))",
  "chat(script_api('world.players')[0]['name'])",
  "script_api('world.set_data', {'key':'points','value': 7})",
  "chat(str(script_api('world.get_data', {'key':'points'})))",
  "script_api('world.set_data', {'key':'points','value': None})",
  "chat(str(script_api('world.get_data', {'key':'points'})))",
  "chat(script_api('entity.query')[0]['type'])",
  "chat(str(script_api('entity.rotation')))",
  "chat(script_api('entity.effects')[0]['type'])",
  "chat(script_api('player.inventory_slot',{'slot':0})['type'])",
  "chat(script_api('player.block_hit')['face'])",
  "chat(script_api('world.weather'))",
  "script_api('entity.impulse', {'vector':[0,1,0]})",
  "script_api('world.particle', {'type':'minecraft:basic_smoke_particle'})",
  "script_api('block.set', {'type':'minecraft:oak_log','position':[0,0,1],'states':{'pillar_axis':'x'}})",
  "chat(script_api('block.read', {'position':[0,0,1]})['type'])",
  "chat(str(len(script_api_names())))"
 ].join("\n")));
 run(createLab(f.world,statePerm)(program,p).entry());
 assert.deepEqual(f.lines.slice(0,-1),["72001","QA","7","None","minecraft:player","[15, 45]","speed","minecraft:apple","Up","Rain","minecraft:oak_log"]);
 assert.equal(Number(f.lines.at(-1)),50);
 assert.equal(saved.size,0);
 assert.deepEqual(natives,[{x:0,y:1,z:0},["minecraft:basic_smoke_particle",{x:0,y:65,z:0}],{pillar_axis:"x"}]);
});
test("Script API does not evaluate arbitrary paths or arguments and cannot modify other players",()=>{
 const f=fake();
 f.world.getEntity=()=>({...f.player,id:"other"});
 for(const expr of [
  "script_api('__proto__')","script_api('entity.damage',{'amount': 2, 'id':'other'})",
  "script_api('entity.remove',{'id':'qa'})","script_api('entity.impulse',{'vector':[999,0,0]})",
  "script_api('block.read',{'unexpected':1})","script_api('world.day',[])",
 ]){
  const data=JSON.parse(source(expr));
  assert.throws(()=>run(createLab(f.world)(data,f.player).entry()),undefined,expr);
 }
});
test("Script API callbacks capture interaction, dimensions and a custom event; reserved wire stays internal",async()=>{
 const f=fake();await install(f);
 stageFixture(f,source([
  "@on_event('interact_entity',entity_type='minecraft:villager_v2')",
  "def use(): chat(event_data()['entity_id'])",
  "@on_event('dimension_change')",
  "def move(): chat(event_data()['to_dimension'])",
  "@on_event('script_event',event_id='demo:test')",
  "def custom(): chat(event_data()['message'])"
 ].join("\n")));
 f.tick(3);
 const target={id:"123",typeId:"minecraft:villager_v2"};
 f.world.afterEvents.playerInteractWithEntity.emit({player:f.player,target});
 f.world.afterEvents.playerDimensionChange.emit({player:f.player,fromDimension:f.player.dimension,toDimension:{id:"minecraft:nether"},fromLocation:{x:0,y:64,z:0},toLocation:{x:1,y:64,z:1}});
 f.system.afterEvents.scriptEventReceive.emit({sourceEntity:f.player,id:"demo:test",message:"yes"});
 f.system.afterEvents.scriptEventReceive.emit({sourceEntity:f.player,id:"demo:test2",message:"no"});
 f.tick(15);assert.deepEqual(f.lines,["123","minecraft:nether","yes"]);
});

test("weather read falls back to None on Bedrock Script API 2.0; script errors identify the API",()=>{
 const f=fake();
 const program=JSON.parse(source("chat(str(script_api('world.weather')))"));
 run(createLab(f.world)(program,f.player).entry());assert.deepEqual(f.lines,["None"]);
 const bad=JSON.parse(source("script_api('world.day')"));
 assert.throws(()=>run(createLab(f.world)(bad,f.player).entry()),/world.day:/);
});

test("typed game APIs expose movement, name tag and time with checked limits",()=>{
 const f=fake();
 f.player.isOnGround=true;
 f.player.isInWater=false;
 f.player.nameTag="Runner";
 const data=JSON.parse(source([
  'from pyworld import script_api, chat',
  'chat(str(script_api("entity.movement")["grounded"]))',
  'chat(str(script_api("entity.movement")["in_water"]))',
  'chat(script_api("entity.name_tag"))',
  'script_api("world.set_time_of_day", {"ticks": 123})',
  'chat(str(script_api("world.time_of_day")))',
 ].join("\n")));
 run(createLab(f.world)(data,f.player).entry());
 assert.deepEqual(f.lines.slice(0,3),["True","False","Runner"]);
 assert.ok(f.ticks.includes(123));
 const bad=JSON.parse(source('from pyworld import script_api\nscript_api("entity.set_name_tag", {"id": None, "text": "Other"})'));
 assert.throws(()=>run(createLab(f.world)(bad,f.player).entry()),e=>e.pyworldLine===2&&e.message.includes("非プレイヤー"));
});

function guideCode(name){
 const guide=readFileSync("USER_GUIDE.html","utf8");
 const blocks=[...guide.matchAll(/<pre data-lab="([^"]+)" data-mode="[^"]+"><code>([\s\S]*?)<\/code><\/pre>/g)];
 const item=blocks.find(row=>row[1]===name);
 assert.ok(item, "missing guide program: "+name);
 const entities={"&lt;":"<","&gt;":">","&amp;":"&","&#x27;":"'","&quot;":'"'};
 return item[2].replace(/&(?:lt|gt|amp|quot|#x27);/g,c=>entities[c]);
}
test("development guide: plain Python handles both sample inputs",()=>{
 for(const [input,expected] of [["3 4 5\n","合計12点: 合格"],["1 2\n","合計3点: もう一度"]]){
  const result=spawnSync("python",["-B","-X","utf8","-c",guideCode("python-score")],{input,encoding:"utf8"});
  assert.equal(result.status,0,result.stderr);
  assert.ok(result.stdout.includes(expected),result.stdout);
 }
});
test("development guide: countdown, build and undo, and command and API results",()=>{
 const f=fake(), records=new Map();
 const engine=name=>createLab(f.world,permutations)(JSON.parse(source(guideCode(name))),f.player,()=>0,records);
 run(engine("countdown").entry());
 assert.deepEqual(f.lines,["あと 3","あと 2","あと 1","スタート"]);
 run(engine("build-line").entry());
 for(let x=0;x<5;x++) assert.equal(f.blocks.get(blockKey(x,64,3)),"minecraft:stone_bricks");
 run(engine("build-undo").entry());
 for(let x=0;x<5;x++) assert.equal(f.blocks.get(blockKey(x,64,3)),"minecraft:air");
 assert.equal(f.lines.at(-1),"元に戻せなかった位置: 0");
 run(engine("command-and-api").entry());
 assert.equal(f.commands.at(-1),"title @s actionbar PyWorld command OK");
 assert.deepEqual(f.lines.slice(-2),["成功数: 1","ワールド時刻: 6010 tick"]);
});
test("development guide: event filters, duplicate prevention, and final clear",async()=>{
 const f=fake();await install(f);
 const ticket="pw1234512345";
 const exec=name=>{
  const send=(verb,body="")=>f.system.afterEvents.scriptEventReceive.emit({id:"pworldind:"+verb,message:ticket+body,sourceEntity:f.player});
  const code=source(guideCode(name));
  send("hello");send("open"," "+code.length);
  for(let i=0;i<Math.ceil(code.length/64);i++)send("part"," "+i+" "+Buffer.from(code.slice(i*64,(i+1)*64)).toString("hex"));
  send("stage");send("go");f.tick(80);
 };
 exec("snowball");
 const item=typeId=>f.world.afterEvents.itemUse.emit({source:f.player,itemStack:{typeId}});
 item("minecraft:apple");f.tick(20);
 for(let i=0;i<3;i++){item("minecraft:snowball");f.tick(20);}
 assert.deepEqual(f.lines.slice(-4),["minecraft:snowball: 1回目","minecraft:snowball: 2回目","minecraft:snowball: 3回目","title:目標達成"]);
 f.player.location.x=-0.5;
 exec("brick-challenge");
 const breakBlock=(x,z)=>{f.world.afterEvents.playerBreakBlock.emit({
   player:f.player,block:{dimension:f.player.dimension,location:{x,y:64,z}},
   brokenBlockPermutation:{type:{id:"minecraft:stone_bricks"}}
  });f.tick(20);};
 breakBlock(2,3);
 breakBlock(-1,3);
 breakBlock(-1,3);
 breakBlock(0,3);
 breakBlock(1,3);
 assert.deepEqual(f.lines.slice(-4),["石レンガを 3 個壊してください","残り 2 個","残り 1 個","title:クリア！"]);
});

function inventoryFixture(){
 const f=fake();
 class Stack{
  constructor(id,amount,name=null){this.typeId=id;this.amount=id.endsWith("_helmet")?Math.min(amount,1):amount;this.nameTag=name;}
  clone(){return new Stack(this.typeId,this.amount,this.nameTag);}
 }
 const slots=[new Stack("minecraft:apple",2,"A"),new Stack("minecraft:apple",4,"B"),undefined,new Stack("minecraft:stone",1)];
 const gear=new Map([["Offhand",new Stack("minecraft:shield",1)]]);
 const writes=[];
 let failSlot=null;
 const c={
  size:slots.length,
  getItem(slot){return slots[slot]?.clone();},
  setItem(slot,item){
   writes.push(slot);
   if(slot===failSlot){failSlot=null;throw Error("mock write failure");}
   slots[slot]=item?.clone();
  }
 };
 const orig=f.player.getComponent.bind(f.player);
 f.player.getComponent=name=>name==="minecraft:inventory"?{container:c}:name==="minecraft:equippable"?{
  getEquipment:key=>key==="Mainhand"?c.getItem(f.player.selectedSlotIndex):gear.get(key)?.clone(),
  setEquipment(key,item){
   if(key==="Offhand"&&item?.typeId==="minecraft:apple")return false;
   if(key==="Mainhand")c.setItem(f.player.selectedSlotIndex,item);
   else gear.set(key,item?.clone());
   return true;
  }
 }:orig(name);
 f.player.selectedSlotIndex=0;
 const execute=program=>run(createLab(f.world,permutations,Stack)(
  JSON.parse(source(program)),f.player).entry());
 return {f,slots,gear,writes,execute,failNextAt:index=>{failSlot=index;}};
}
test("inventory preflight: insufficient count makes no writes; exact consumption preserves remaining metadata",()=>{
 const x=inventoryFixture();
 x.execute([
  'chat(str(script_api("player.has_item", {"type":"minecraft:apple", "count":6})))',
  'chat(str(script_api("player.has_item", {"type":"minecraft:shield"})))',
  'bad = script_api("player.consume_item", {"type":"minecraft:apple", "count":7})',
  'chat(str(bad["ok"]))',
  'chat(str(bad["removed"]))',
  'chat(str(bad["remaining"]))',
 ].join("\n"));
 assert.deepEqual(x.f.lines,["True","False","False","0","6"]);
 assert.deepEqual(x.writes,[]);
 x.execute([
  'got = script_api("player.consume_item", {"type":"minecraft:apple", "count":3})',
  'chat(str(got["ok"]))',
  'chat(str(got["removed"]))',
  'chat(str(got["remaining"]))',
 ].join("\n"));
 assert.deepEqual(x.f.lines.slice(-3),["True","3","3"]);
 assert.deepEqual(x.writes,[0,1]);
 assert.equal(x.slots[0],undefined);
 assert.deepEqual([x.slots[1].amount,x.slots[1].nameTag],[3,"B"]);
 x.execute('script_api("player.consume_item", {"type":"minecraft:apple", "count":3})');
 assert.equal(x.slots[1],undefined);
 assert.equal(x.gear.get("Offhand").typeId,"minecraft:shield");
});
test("inventory slots refuse accidental overwrites, bounds, clamping and implicit clear",()=>{
 const x=inventoryFixture();
 for(const options of [
  '{"slot":0,"type":"minecraft:stone"}',
  '{"slot":4,"type":"minecraft:stone"}',
  '{"slot":2,"type":"minecraft:iron_helmet","count":2}',
  '{"slot":2,"type":None}',
 ]){
  assert.throws(()=>x.execute('script_api("player.set_inventory_slot", '+options+')'));
 }
 assert.deepEqual(x.writes,[]);
 x.execute('script_api("player.set_inventory_slot", {"slot":2,"type":"minecraft:apple","count":3})');
 assert.equal(x.slots[2].amount,3);
 x.execute('script_api("player.set_inventory_slot", {"slot":0,"type":"minecraft:stone","replace":True})');
 assert.equal(x.slots[0].typeId,"minecraft:stone");
 x.execute('script_api("player.set_inventory_slot", {"slot":2,"type":None,"replace":True})');
 assert.equal(x.slots[2],undefined);
});
test("equipment reads six slots, respects occupied positions and preserves game rejection",()=>{
 const x=inventoryFixture();
 x.execute([
  'eq = script_api("player.equipment")',
  'chat(str(len(eq)))',
  'chat(eq["mainhand"]["type"])',
  'chat(script_api("player.equipment_slot", {"slot":"offhand"})["type"])',
  'chat(str(script_api("player.set_equipment_slot", {"slot":"head","type":"minecraft:iron_helmet"})))',
  'chat(str(script_api("player.set_equipment_slot", {"slot":"offhand","type":"minecraft:apple","replace":True})))',
 ].join("\n"));
 assert.deepEqual(x.f.lines,["6","minecraft:apple","minecraft:shield","True","False"]);
 assert.equal(x.gear.get("Head").typeId,"minecraft:iron_helmet");
 assert.equal(x.gear.get("Offhand").typeId,"minecraft:shield");
 assert.throws(()=>x.execute('script_api("player.set_equipment_slot", {"slot":"head","type":None})'));
 x.execute('script_api("player.set_equipment_slot", {"slot":"head","type":None,"replace":True})');
 assert.equal(x.gear.get("Head"),undefined);
});
test("inventory consume rolls back original stacks if a subsequent slot write fails",()=>{
 const x=inventoryFixture();
 x.failNextAt(1);
 assert.throws(()=>x.execute('script_api("player.consume_item", {"type":"minecraft:apple","count":3})'),/mock write failure/);
 assert.deepEqual(x.slots.slice(0,2).map(i=>[i.amount,i.nameTag]),[[2,"A"],[4,"B"]]);
 assert.deepEqual(x.writes,[0,1,1,0]);
});

function runScore(f, code, player=f.player) {
 const program=JSON.parse(source("from pyworld import script_api, set_score, get_score, chat\n"+code));
 run(createLab(f.world)(program,player).entry());
}
test("world scoreboard uses player identity and persists across runs, unlike temporary score",()=>{
 const f=fake();
 runScore(f,[
  'chat(str(script_api("scoreboard.get", {"objective": "pyw_race"})))',
  'chat(str(script_api("scoreboard.create", {"objective": "pyw_race", "display_name": "レース"})))',
  'chat(str(script_api("scoreboard.get", {"objective": "pyw_race"})))',
  'chat(str(script_api("scoreboard.add", {"objective": "pyw_race", "value": 3})))',
  'set_score("pyw_race", 90)',
  'chat(str(get_score("pyw_race")))',
 ].join("\n"));
 runScore(f,[
  'chat(str(script_api("scoreboard.create", {"objective": "pyw_race", "display_name": "変更しない"})))',
  'chat(str(script_api("scoreboard.get", {"objective": "pyw_race"})))',
  'chat(str(get_score("pyw_race")))',
 ].join("\n"));
 assert.deepEqual(f.lines,["None","True","None","3","90","False","3","0"]);
 const second={...f.player,id:"another"};
 runScore(f,'chat(str(script_api("scoreboard.set", {"objective": "pyw_race", "value": 0})))',second);
 runScore(f,'chat(str(script_api("scoreboard.get", {"objective": "pyw_race"})))',second);
 assert.deepEqual(f.lines.slice(-2),["0","0"]);
 const objective=f.world.scoreboard.getObjective("pyw_race");
 assert.equal(objective.displayName,"レース");
 assert.equal(objective.getScore(f.player),3);
 assert.equal(objective.getScore(second),0);
});
test("world scoreboard rejects invalid IDs, internal objective, other targets, and missing objectives",()=>{
 const f=fake(), internal=f.world.scoreboard.addObjective("pworld_ind","Internal");
 internal.setScore(f.player,75);
 for(const [code, error] of [
  ['script_api("scoreboard.get", {"objective": "pworld_ind"})', /pyw_/],
  ['script_api("scoreboard.set", {"objective": "pworld_ind", "value": 9})', /pyw_/],
  ['script_api("scoreboard.create", {"objective": "pyw_"})', /pyw_/],
  ['script_api("scoreboard.create", {"objective": "pyw_abcdefghijklm"})', /pyw_/],
  ['script_api("scoreboard.create", {"objective": "pyw_a\\n"})', /pyw_/],
  ['script_api("scoreboard.create", {"objective": "pyw_ok", "display_name": " "})', /表示名/],
  ['script_api("scoreboard.set", {"objective": "pyw_ok", "value": 1, "target": "@a"})', /引数/],
  ['script_api("scoreboard.set", {"objective": "pyw_ok", "value": 1})', /先に scoreboard/],
  ['script_api("scoreboard.add", {"objective": "pyw_ok", "value": 1})', /先に scoreboard/],
 ]) assert.throws(()=>runScore(f,code),error);
 assert.equal(internal.getScore(f.player),75);
 assert.equal(f.world.scoreboard.getObjective("pyw_ok"),undefined);
});
test("world scoreboard handles signed 32-bit edges without wraparound or partial writes",()=>{
 const f=fake();
 runScore(f,'script_api("scoreboard.create", {"objective": "pyw_abcdefghijkl"})');
 const obj=f.world.scoreboard.getObjective("pyw_abcdefghijkl");
 for(const [edge,delta] of [[2147483647,1],[-2147483648,-1]]){
  runScore(f,'script_api("scoreboard.set", {"objective": "pyw_abcdefghijkl", "value": '+edge+'})');
  assert.throws(()=>runScore(f,'script_api("scoreboard.add", {"objective": "pyw_abcdefghijkl", "value": '+delta+'})'),/範囲外/);
  assert.equal(obj.getScore(f.player),edge);
 }
 runScore(f,'chat(str(script_api("scoreboard.add", {"objective": "pyw_abcdefghijkl", "value": -1+2})))');
 assert.equal(f.lines.at(-1),"-2147483647");
 for(const value of ["2147483648","-2147483649","True","1.5",'"3"']){
  assert.throws(()=>runScore(f,'script_api("scoreboard.set", {"objective": "pyw_abcdefghijkl", "value": '+value+'})'),/範囲外/);
 }
 assert.equal(obj.getScore(f.player),-2147483647);
});
test("new scoreboard actions run through the bridge only on explicit Go", {timeout:12000}, async t=>{
 const f=fake(),h=await rig(t,f);await h.connect();
 h.send({action:"stage",payload:source([
  'script_api("scoreboard.create", {"objective": "pyw_qa"})',
  'result = script_api("scoreboard.add", {"objective": "pyw_qa", "value": 6})',
  'chat(str(result))',
 ].join("\n"))});
 await h.wait("armed");f.tick(80);
 assert.equal(f.world.scoreboard.getObjective("pyw_qa"),undefined);
 h.send({action:"go"});await h.wait("running");f.tick(80);
 assert.equal(f.world.scoreboard.getObjective("pyw_qa").getScore(f.player),6);
 assert.deepEqual(f.lines,["6"]);
 h.send({action:"quit"});
});

const recoveryPayload=()=>source("from pyworld import chat\nchat('run once')");
test("initial silence keeps the same approved connection and never queues actions", {timeout:18000}, async t=>{
 const f=fake();let block=true;
 const h=await rig(t,f,{manualReady:true,before:()=>!block});
 const sock=await h.connect();
 await h.wait("handshake");await h.wait("waiting");
 h.send({action:"stage",payload:recoveryPayload()});h.send({action:"go"});
 assert.equal(sock.readyState,WebSocket.OPEN);
 block=false;
 const restored=await h.wait("ready");
 assert.equal(restored.packVersion,"1.0.0");assert.equal(restored.restored,true);
 f.tick(100);assert.deepEqual(f.lines,[]);
 assert.equal(h.issued.filter(c=>c.startsWith("scriptevent pworldind:open ")).length,0);
 assert.equal(h.events.filter(e=>e.event==="handshake").length,1);
 h.send({action:"stage",payload:recoveryPayload()});await h.wait("armed");
 h.send({action:"go"});await h.wait("running");f.tick(50);assert.deepEqual(f.lines,["run once"]);
});
test("heartbeat timeout recovers without reinitializing a running program", {timeout:18000}, async t=>{
 const f=fake();let block=false;
 const h=await rig(t,f,{before:()=>!block,legacy:true});const sock=await h.connect();
 h.send({action:"stage",payload:recoveryPayload()});await h.wait("armed");
 h.send({action:"go"});await h.wait("running");f.tick(50);
 block=true;await h.wait("waiting");const from=h.events.length;block=false;
 assert.equal((await h.wait("running",from)).restored,true);
 assert.equal(sock.readyState,WebSocket.OPEN);
 assert.equal(h.issued.filter(c=>c.startsWith("scriptevent pworldind:hello ")).length,1);
 assert.equal(h.issued.filter(c=>c.startsWith("scriptevent pworldind:go ")).length,1);
 f.tick(50);assert.deepEqual(f.lines,["run once"]);
});
test("a timed-out Go never gets replayed and recovery discards stale staged code", {timeout:28000}, async t=>{
 const f=fake();let dropGo=true;
 const h=await rig(t,f,{before:cmd=>!(dropGo&&cmd.startsWith("scriptevent pworldind:go "))});
 const sock=await h.connect();
 h.send({action:"stage",payload:recoveryPayload()});await h.wait("armed");
 const from=h.events.length;
 h.send({action:"go"});const w=await h.wait("waiting",from);assert.equal(w.reason,"operation");
 dropGo=false;
 await h.wait(e=>e.event==="ready"&&e.restored,from);f.tick(50);
 assert.equal(sock.readyState,WebSocket.OPEN);
 assert.equal(h.issued.filter(c=>c.startsWith("scriptevent pworldind:go ")).length,1);assert.deepEqual(f.lines,[]);
 const next=h.events.length;
 h.send({action:"stage",payload:recoveryPayload()});await h.wait("armed",next);
 h.send({action:"go"});await h.wait("running",next);f.tick(50);
 assert.deepEqual(f.lines,["run once"]);
});
test("signalling disconnect during the initial wait returns to idle and allows a new pairing", {timeout:18000}, async t=>{
 const f=fake();let block=true;
 const h=await rig(t,f,{manualReady:true,before:()=>!block});const first=await h.connect();
 await h.wait("handshake");await h.wait("waiting");const i=h.events.length;
 h.send({action:"disconnect"});await h.wait("idle",i);assert.notEqual(first.readyState,WebSocket.OPEN);
 block=false;const second=await h.connect();await h.wait("ready",i);assert.equal(second.readyState,WebSocket.OPEN);
 assert.deepEqual(f.lines,[]);
});
test("expired game session is re-established without re-pairing or replaying the code", {timeout:18000}, async t=>{
 const f=fake();const h=await rig(t,f);const sock=await h.connect();
 h.send({action:"stage",payload:recoveryPayload()});await h.wait("armed");
 h.send({action:"go"});await h.wait("running");f.tick(50);
 const old=Date.now;Date.now=()=>old()+22000;
 try{f.tick(1);}finally{Date.now=old;}
 const i=h.events.length;await h.wait("waiting",i);await h.wait("ready",i);
 assert.equal(sock.readyState,WebSocket.OPEN);
 assert.equal(h.issued.filter(c=>c.startsWith("scriptevent pworldind:hello ")).length,2);
 assert.equal(h.issued.filter(c=>c.startsWith("scriptevent pworldind:go ")).length,1);
 f.tick(50);assert.deepEqual(f.lines.filter(line=>!line.startsWith("[PyWorld] ")),["run once"]);
});

test("twenty edits run and stop on a single connection without old intervals or callbacks", {timeout:40000}, async t=>{
 const f=fake(),h=await rig(t,f);const sock=await h.connect();
 h.send({action:"trace_mode",enabled:false});
 const expected=[];
 for(let i=1;i<=20;i++){
  const payload=source(
   "from pyworld import chat, on_event, wait\nchat('run-"+i+"')\n"+
   "@on_event('interval', seconds=0.1)\ndef interval():\n    chat('tick-"+i+"')\n    wait(3)\n    chat('stale-"+i+"')\n");
  const start=h.events.length;
  h.send({action:"stage",payload});
  await h.wait("armed",start);
  f.tick(20);
  assert.deepEqual(f.lines,expected,"no output before explicit start, round "+i);
  h.send({action:"go"});await h.wait("running",start);
  f.tick(8);
  expected.push("run-"+i,"tick-"+i);
  assert.deepEqual(f.lines,expected,"one correct interval, round "+i);
  const stopping=h.events.length;
  h.send({action:"stop"});await h.wait("ready",stopping);
  f.tick(80);
  assert.deepEqual(f.lines,expected,"no old callback after stop, round "+i);
  assert.equal(sock.readyState,WebSocket.OPEN);
 }
 assert.equal(h.events.filter(e=>e.event==="handshake").length,1);
 assert.equal(h.issued.filter(c=>c.startsWith("scriptevent pworldind:hello ")).length,1);
 h.send({action:"quit"});
});

test("stop requested during game silence is acknowledged before making the connection ready again", {timeout:22000}, async t=>{
 const f=fake();let block=false;
 const h=await rig(t,f,{before:()=>!block});const sock=await h.connect();
 h.send({action:"trace_mode",enabled:false});
 const payload=source("from pyworld import chat, wait\nchat('started')\nwait(3)\nchat('stale')");
 h.send({action:"stage",payload});await h.wait("armed");
 h.send({action:"go"});await h.wait("running");f.tick(5);
 assert.deepEqual(f.lines,["started"]);
 block=true;await h.wait("waiting");
 const start=h.events.length;
 h.send({action:"stop"});
 await h.wait(e=>e.event==="waiting"&&e.reason==="operation",start);
 const commands=h.issued.length;
 block=false;
 await h.wait(e=>e.event==="ready"&&e.restored&&e.stopped,start);
 assert.match(h.issued.slice(commands).find(c=>c.startsWith("scriptevent ")),/pworldind:stop /);
 assert.equal(sock.readyState,WebSocket.OPEN);
 f.tick(100);assert.deepEqual(f.lines,["started"]);
 assert.equal(h.issued.filter(c=>c.startsWith("scriptevent pworldind:go ")).length,1);
 assert.equal(h.events.filter(e=>e.event==="handshake").length,1);
});

test("1.0.0 reports wait and completion with trace disabled, then can execute again", {timeout:14000}, async t=>{
 const f=fake(),h=await rig(t,f);await h.connect();
 assert.equal((await h.wait("ready")).packVersion,"1.0.0");
 h.send({action:"trace_mode",enabled:false});
 await h.wait(e=>e.event==="trace"&&e.line===0);
 const start=h.events.length;
 h.send({action:"stage",payload:source("from pyworld import chat, wait\nchat('begin')\nwait(5)\nchat('end')")});
 await h.wait("armed",start);
 h.send({action:"go"});assert.equal((await h.wait("running",start)).reportsState,true);
 f.tick(3);
 await h.wait(e=>e.event==="run_state"&&e.state==="waiting",start);
 assert.deepEqual(f.lines,["begin"]);
 f.tick(110);await h.wait(e=>e.event==="run_state"&&e.state==="complete",start);
 assert.deepEqual(f.lines,["begin","end"]);
 assert.ok(!h.events.slice(start).some(e=>e.event==="trace"));
 const next=h.events.length;
 h.send({action:"stage",payload:recoveryPayload()});
 await h.wait("armed",next);
 h.send({action:"go"});await h.wait("running",next);f.tick(60);
 await h.wait(e=>e.event==="run_state"&&e.state==="complete",next);
 assert.deepEqual(f.lines,["begin","end","run once"]);
 assert.equal(h.events.filter(e=>e.event==="handshake").length,1);
});

test("1.0.0 distinguishes event wait, explicit wait inside a callback, and errors with a cause", {timeout:16000}, async t=>{
 const f=fake(),h=await rig(t,f);await h.connect();
 h.send({action:"trace_mode",enabled:false});
 const start=h.events.length;
 h.send({action:"stage",payload:source("from pyworld import on_event, wait, chat\n@on_event('item_use')\ndef used():\n    wait(3)\n    zero=0\n    chat(str(4/zero))")});
 await h.wait("armed",start);
 h.send({action:"go"});await h.wait("running",start);
 f.tick(3);
 await h.wait(e=>e.event==="run_state"&&e.state==="listening",start);
 f.world.afterEvents.itemUse.emit({source:f.player,itemStack:{typeId:"minecraft:snowball"}});
 f.tick(2);
 await h.wait(e=>e.event==="run_state"&&e.state==="waiting",start);
 f.tick(70);
 const failure=await h.wait("runtime_error",start);
 assert.equal(failure.line,6);assert.match(failure.reason,/0で割/);
 assert.ok(!h.events.slice(start).some(e=>e.event==="run_state"&&e.state==="complete"));
});

test("first-run lesson traces if and while in order",()=>{
 const f=fake();
 run(createLab(f.world,permutations)(sample("if_while_trace"),f.player).entry());
 assert.deepEqual(f.lines,["title:奇数: 1","title:偶数: 2","title:奇数: 3","title:偶数: 4","title:おわり"]);
});
test("starter build places twelve bricks, can undo, and refuses occupied space",()=>{
 const f=fake(),builds=new Map(),lab=createLab(f.world,permutations);
 run(lab(sample("starter_build"),f.player,()=>0,builds).entry());
 assert.equal([...f.blocks.values()].filter(x=>x==="minecraft:stone_bricks").length,12);
 assert.match(f.lines.at(-1),/12/);
 run(lab(JSON.parse(source('restore_blocks("starter-build")')),f.player,()=>0,builds).entry());
 assert.ok([...f.blocks.values()].every(x=>x==="minecraft:air"));
 const g=fake();
 g.blocks.set(blockKey(-1,64,3),"minecraft:dirt");
 assert.throws(()=>run(createLab(g.world,permutations)(sample("starter_build"),g.player).entry()));
 assert.deepEqual([...g.blocks.values()],["minecraft:dirt"]);
});
