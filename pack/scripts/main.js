import { world, system, BlockPermutation, ItemStack } from "@minecraft/server";
import { createLab } from "./runtime.js";

const objective = "pworld_ind";
const diagnostic = "pw_runtime_error";
// State reply values and diagnostic reason IDs are part of the 0.4.7 bridge protocol.
const statusCode={running:1,waiting:2,listening:3,complete:4};
const diagnosticStride=50001;
function classifyError(error){
 const s=String(error?.message??error);
 if(/未定義|関数が存在しません/.test(s))return 1;
 if(/辞書にキーがありません|インデックス|添字/.test(s))return 2;
 if(/0では割れ|0で割|ゼロ|division by zero/i.test(s))return 3;
 if(/40回|96回|予算|命令数が上限|実行量|実行上限|処理上限|ステップ上限/.test(s))return 4;
 if(/^run_command:|マイクラがコマンドを拒否/.test(s))return 5;
 if(/範囲外|必要です|指定してください|引数|未対応/.test(s))return 6;
 return 0;
}
function failRun(r,error){
 const line=error?.pyworldLine??0;
 stop();renew();mark(diagnostic,line+1+diagnosticStride*classifyError(error));
 r.player.sendMessage("[PyWorld] 実行エラー"+(line?"（"+line+"行）":"")+": "+String(error?.message??error));
}
function stateOfRun(){
 const r=flow.run;
 if(!r)return 0;
 if(job?.wait&&job.tick>system.currentTick)return statusCode.waiting;
 if(job||queue.length)return statusCode.running;
 return r.data.events.some(([kind])=>kind!=="run")?statusCode.listening:statusCode.complete;
}
const MAX = 36_000;
const TTL = 20_000;
const flow = { owner:null, pending:null, run:null, until:0, builds:new Map() };
let transfer=null, queue=[], job=null;
const local = createLab(world,BlockPermutation,ItemStack);
function mark(ticket,code){
 const board=world.scoreboard.getObjective(objective)??world.scoreboard.addObjective(objective,"PyWorld session");
 board.setScore(ticket,code);
}
function actor(event){return event.sourceEntity?.typeId==="minecraft:player"?event.sourceEntity:null;}
function stop(){queue=[];job=null;flow.pending=null;flow.run=null;flow.until=0;}
function schedule(factory){
 if(queue.length>=24)return;
 queue.push(factory);
}
function scheduleInterval(name,factory){
 if(job?.iter.intervalName===name||queue.some(f=>f.intervalName===name))return;
 factory.intervalName=name;
 schedule(factory);
}
function dispatch(event, player, snapshot={}, matches=()=>true){
 const r=flow.run;
 if(!r||player?.id!==flow.owner)return;
 const data={kind:event,dimension:player.dimension.id,...snapshot};
 for(const [kind,name,options] of r.data.events)if(kind===event&&matches(options))schedule(()=>r.engine.event(name,data));
}
function blockEvent(kind,ev,type){
 const {x,y,z}=ev.block.location;
 const snapshot={x,y,z,position:[x,y,z],block:type,dimension:ev.block.dimension.id};
 const item=ev.beforeItemStack??ev.itemStack;
 if(item)snapshot.item=item.typeId;
 dispatch(kind,ev.player,snapshot,o=>!o.block||o.block===type);
}
function ready(program,player){
 if(!program||program.version!==1||!Array.isArray(program.entry)||typeof program.functions!=="object"||!program.functions||Array.isArray(program.functions)||!Array.isArray(program.events)||program.events.length>64||Object.keys(program.functions).length>128)throw Error("不正なプログラムです。");
 for(const [kind,name,options] of program.events) {
  if(!Object.hasOwn(program.functions,name)||typeof options!=="object"||!options||!["run","join","break","place","interact_block","interval","kill","hurt","item_use","mob_kill","button","respawn","enter_region","leave_region","interact_entity","dimension_change","script_event"].includes(kind))throw Error("不正なイベントです。");
  if(kind==="interval"&&!(Number.isFinite(options.seconds??1)&&(options.seconds??1)>=0.05&&(options.seconds??1)<=3600))throw Error("繰り返し時間が範囲外です。");
 }
 const run={data:program,player,clock:system.currentTick,line:0,finished:0,trace:false};
 run.engine=local(program,player,()=>system.currentTick,flow.builds,line=>{if(run.trace)run.line=line;});
 return run;
}
function renew(){flow.until=Date.now()+TTL;}
function listener(event){
 if(!event.id.startsWith("pworldind:")){
  const person=actor(event);
  if(person)dispatch("script_event",person,{event_id:event.id,message:event.message},o=>!o.event_id||o.event_id===event.id);
  return;
 }
 const players=world.getAllPlayers();
 const person=actor(event)??(!event.sourceEntity&&players.length===1?players[0]:null), fields=event.message.split(" "), ticket=fields[0];
 if(!person||!/^pw[a-z0-9]{10}$/.test(ticket))return;
 try{
  const verb=event.id.slice(10);
  if(verb==="hello"){if(flow.owner&&flow.owner!==person.id&&Date.now()<flow.until)throw Error("別のプレイヤーが使用中です。");stop();transfer=null;flow.builds.clear();flow.owner=person.id;renew();mark(diagnostic,0);mark(ticket,53);return;}
  if(person.id!==flow.owner)throw Error("別のプレイヤーの接続です。");
  if(verb!=="stop"&&Date.now()>flow.until)throw Error("接続待ち時間を超えました。つなぎ直してください。");
  if(verb==="keep"){renew();mark(ticket,42);return;}
  if(verb==="state"){mark(ticket,stateOfRun());return;}
  if(verb==="trace"){
   const r=flow.run;
   const value=r?.line?(job?r.line:system.currentTick-r.finished<=20?50000+r.line:0):0;
   mark(ticket,value===Number(fields[1])?100001:value);
   return;
  }
  if(verb==="trace_mode"){if(flow.run){flow.run.trace=fields[1]==="1";flow.run.line=0;}mark(ticket,42);return;}
  if(verb==="stop"){stop();transfer=null;renew();mark(ticket,42);return;}
  if(verb==="open"){
   const total=Number(fields[1]);if(!Number.isInteger(total)||total<2||total>MAX)throw Error("送信サイズが範囲外です。");
   transfer={ticket,total,parts:[],size:0,index:0};
   renew();mark(ticket,42);return;
  }
  if(verb==="part"){
   const [_,index,chunk]=fields;
   if(!transfer||transfer.ticket!==ticket||Number(index)!==transfer.index||!/^(?:[0-9a-f]{2}){1,64}$/.test(chunk))throw Error("送信順またはチャンク形式が無効です。");
   if(transfer.size+chunk.length/2>transfer.total)throw Error("送信サイズが一致しません。");
   transfer.parts.push(chunk.replace(/../g,x=>String.fromCharCode(Number.parseInt(x,16))));
   transfer.index++;transfer.size+=chunk.length/2;
   renew();return;
  }
  if(verb==="stage"){
   if(!transfer||transfer.ticket!==ticket||transfer.total!==transfer.size)throw Error("送信データが不足しています。");
   const next=ready(JSON.parse(transfer.parts.join("")),person);
   transfer=null;stop();flow.pending=next;renew();mark(ticket,42);return;
  }
  if(verb==="go"){
   if(!flow.pending)throw Error("開始待ちのコードがありません。");
   flow.run=flow.pending;flow.pending=null;flow.run.clock=system.currentTick;
   flow.run.trace=fields[1]==="1";
   mark(diagnostic,0);
   schedule(()=>flow.run.engine.entry());
   dispatch("run",person);
   renew();mark(ticket,42);return;
  }
  throw Error("未対応の接続操作です。");
 }catch(error){
  if(transfer?.ticket===ticket)transfer=null;
  mark(ticket,-7);
  person.sendMessage("[PyWorld] "+error.message);
 }
}
system.afterEvents.scriptEventReceive.subscribe(listener);
system.runInterval(()=>{
 if(flow.until&&Date.now()>flow.until){stop();transfer=null;flow.builds.clear();flow.owner=null;return;}
 const r=flow.run;
 if(!r)return;
 try{
  for(const event of r.engine.pollRegions()){
   const {kind,region,...snapshot}=event;
   dispatch(kind,r.player,{region,...snapshot},o=>!o.region||o.region===region);
  }
 }catch(error){failRun(r,error);return;}
 const elapsed=system.currentTick-r.clock;
 for(const [kind,name,options] of r.data.events){
  if(kind==="interval"&&elapsed>0&&elapsed%Math.round((options.seconds??1)*20)===0){
   // Never replay a backlog of interval callbacks after a long build or wait.
   if(!job&&queue.length<24){
    const tick=system.currentTick;
    scheduleInterval(name,()=>r.engine.event(name,{kind:"interval",tick,dimension:r.player.dimension.id}));
   }
  }
 }
 if(!job&&queue.length){const factory=queue.shift();job={iter:factory(),tick:system.currentTick};job.iter.intervalName=factory.intervalName;}
 if(!job||job.tick>system.currentTick)return;
 try {
  for(let n=0;n<48;n++){
   const next=job.iter.next();
   if(next.done){job=null;r.finished=system.currentTick;break;}
   job.wait=Boolean(next.value?.waitTicks);
   const delay=job.wait?next.value.waitTicks:next.value;
   if(delay>0){job.tick=system.currentTick+delay;break;}
  }
 }catch(error){
  failRun(r,error);
 }
},1);
world.afterEvents.playerSpawn.subscribe(ev=>{dispatch(ev.initialSpawn?"join":"respawn",ev.player);});
world.afterEvents.playerBreakBlock.subscribe(ev=>blockEvent("break",ev,ev.brokenBlockPermutation.type.id));
world.afterEvents.playerPlaceBlock?.subscribe(ev=>blockEvent("place",ev,ev.block.typeId));
world.afterEvents.playerInteractWithBlock?.subscribe(ev=>{if(ev.isFirstEvent!==false)blockEvent("interact_block",ev,ev.block.typeId);});
world.afterEvents.entityHealthChanged.subscribe(ev=>{if(ev.newValue<ev.oldValue)dispatch("hurt",ev.entity,{damage:ev.oldValue-ev.newValue,health:ev.newValue});});
world.afterEvents.itemUse.subscribe(ev=>dispatch("item_use",ev.source,{item:ev.itemStack.typeId},x=>ev.itemStack.typeId===(x.item??"minecraft:snowball")));
world.afterEvents.buttonPush.subscribe(ev=>{
 const {x,y,z}=ev.block.location;
 dispatch("button",ev.source,{x,y,z,position:[x,y,z],block:ev.block.typeId},o=>{
  return x===(o.x??0)&&y===(o.y??0)&&z===(o.z??0)&&ev.block.dimension.id==="minecraft:"+(o.dimension??"overworld");
 });
});
world.afterEvents.entityDie.subscribe(ev=>{
 const p=ev.damageSource.damagingEntity??ev.damageSource.damagingProjectile?.getComponent("minecraft:projectile")?.owner;
 if(ev.deadEntity.typeId==="minecraft:player")return;
 let hostile=false;
 try {hostile=Boolean(ev.deadEntity.getComponent("minecraft:type_family")?.hasTypeFamily("monster"));}
 catch {}
 const snapshot={mob:ev.deadEntity.typeId};
 if(hostile)dispatch("kill",p,snapshot);
 dispatch("mob_kill",p,snapshot,a=>a.mob==="all"||(a.mob??"monsters")==="monsters"&&hostile||a.mob===ev.deadEntity.typeId);
});

world.afterEvents.playerInteractWithEntity?.subscribe(e=>{
 const target=e.target, item=e.beforeItemStack??e.itemStack;
 dispatch("interact_entity",e.player,{entity_id:target.id,entity_type:target.typeId,item:item?.typeId??null},o=>!o.entity_type||o.entity_type===target.typeId);
});
world.afterEvents.playerDimensionChange?.subscribe(e=>{
 const loc=p=>[p.x,p.y,p.z];
 dispatch("dimension_change",e.player,{from_dimension:e.fromDimension.id,to_dimension:e.toDimension.id,from_position:loc(e.fromLocation),to_position:loc(e.toLocation)});
});
