/* Independent PyWorld action interpreter. Data only: no JavaScript eval. */
import { commandNames, parseWorldCommand } from "./command_tools.js";
const CONTINUE = Symbol("continue");
const BREAK = Symbol("break");
const RETURN = Symbol("return");
const own = (o,k) => Object.hasOwn(o,k);
const truth = v => Array.isArray(v) || v instanceof Map ? v.length!==undefined ? v.length>0 : v.size>0 : Boolean(v);
const fail = m => { throw Error(m); };
const num = v => typeof v==="number" && Number.isFinite(v) && Math.abs(v)<=1e12 ? v : fail("数値が範囲外です。");
const int = (v,min,max) => Number.isInteger(v)&&v>=min&&v<=max ? v : fail("整数が範囲外です。");
const string = (v,max=1000) => typeof v==="string" && v.length<=max ? v : fail("文字列が必要、または長すぎます。");
const inside = (v,list) => list.includes(v) ? v : fail("指定値に対応していません。");
const id = v => /^minecraft:[a-z0-9_]{1,80}$/.test(string(v,90)) ? v : fail("minecraft: から始まるIDが必要です。");
const EDIT_LIMIT=4096;
const isAir=type=>["minecraft:air","minecraft:cave_air","minecraft:void_air"].includes(type);
const scopeName = v=>inside(v,["player","world"]);
const pystr=v=>v===null?"None":typeof v==="boolean"?(v?"True":"False"):Array.isArray(v)?"["+v.map(pystr).join(", ")+"]":String(v);
function xyz(a) {
 if(!Array.isArray(a)||a.length!==3) fail("座標はXYZの3項目です。");
 return {x:int(a[0],-30_000_000,30_000_000),y:int(a[1],-1024,1024),z:int(a[2],-30_000_000,30_000_000)};
}
function args(names, values, kw, defaults={}) {
 if(values.length>names.length) fail("引数が多すぎます。");
 const result=Object.create(null), used=new Set();
 names.slice(0,values.length).forEach((name,i)=>{result[name]=values[i];used.add(name);});
 for(const [name,value] of kw){
  if(!names.includes(name)||used.has(name)) fail("不明または重複した引数: "+name);
  result[name]=value;used.add(name);
 }
 for(const name of names) {
  if(!own(result,name)&&own(defaults,name)) result[name]=defaults[name];
  if(!own(result,name)) fail("引数が必要です: "+name);
 }
 return result;
}
function span(vals) {
 if(vals.length<1||vals.length>3) fail("rangeの引数は1〜3個です。");
 let [a,b,s=1]=vals.length===1?[0,vals[0]]:vals;
 a=int(a,-1e6,1e6);b=int(b,-1e6,1e6);s=int(s,-1e6,1e6);
 if(s===0) fail("rangeの刻みは0にできません。");
 const r=[];
 for(let n=a;s>0?n<b:n>b;n+=s){ if(r.length>=1000)fail("rangeは1000項目までです。");r.push(n); }
 return r;
}
function bin(op,a,b) {
 if(op==="+"){
  if(typeof a==="string"&&typeof b==="string")return string(a+b);
  if(Array.isArray(a)&&Array.isArray(b)&&a.length+b.length<=1000)return [...a,...b];
 }
 a=num(a);b=num(b);
 if(["/","//","%"].includes(op)&&b===0)fail("0で割れません。");
 const fn={"+":()=>a+b,"-":()=>a-b,"*":()=>a*b,"/":()=>a/b,"//":()=>Math.floor(a/b),"%":()=>a-Math.floor(a/b)*b,"**":()=>a**b}[op];
 return num(fn?fn():fail("演算に対応していません。"));
}
const collection = x=>Array.isArray(x)?x.slice():x instanceof Map?[...x.keys()]:typeof x==="string"?Array.from(x):fail("反復できない値です。");
function slot(container,key){
 if(container instanceof Map)return {exists:container.has(key),read:()=>container.get(key),write:x=>{if(!container.has(key)&&container.size>=1000)fail("辞書は1000項目までです。");container.set(key,x);}};
 if(!Array.isArray(container)&&typeof container!=="string")fail("添字はリスト・文字列・辞書です。");
 const i=int(key,-container.length,container.length-1), n=i<0?container.length+i:i;
 return {exists:true,read:()=>container[n],write:x=>{if(!Array.isArray(container))fail("文字列の一部を代入できません。");container[n]=x;}};
}
function method(name,target,values){
 if(name==="get"&&target instanceof Map){const a=args(["key","default"],values,[],{default:null});return target.has(a.key)?target.get(a.key):a.default;}
 if(name==="append"&&Array.isArray(target)){const a=args(["item"],values,[]);if(target.length>=1000)fail("リストは1000項目までです。");target.push(a.item);return null;}
 if(name==="pop"&&Array.isArray(target)){const {index}=args(["index"],values,[],{index:-1});const n=int(index,-target.length,target.length-1);return target.splice(n<0?target.length+n:n,1)[0];}
 if(["keys","values","items"].includes(name)&&target instanceof Map){args([],values,[]);return name==="keys"?[...target.keys()]:name==="values"?[...target.values()]:[...target.entries()];}
 return fail("その値では "+name+" を使えません。");
}
function eq(a,b) {
 if(Array.isArray(a)||Array.isArray(b))return Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((x,i)=>eq(x,b[i]));
 return a===b;
}
function cmp(op,a,b) {
 if(op==="==")return eq(a,b);
 if(op==="!=")return !eq(a,b);
 if(op==="is"||op==="is not"){if(a!==null&&b!==null)fail("is は None の判定専用です。");return op==="is"?a===b:a!==b;}
 if(op==="in"||op==="not in"){
  const match=Array.isArray(b)?b.some(x=>eq(a,x)):b instanceof Map?b.has(a):typeof b==="string"?b.includes(string(a)):fail("inの対象はリスト・辞書・文字列です。");
  return op==="in"?match:!match;
 }
 if(!(typeof a===typeof b&&["string","number"].includes(typeof a)))fail("比較できない型です。");
 if(op==="<")return a<b;if(op==="<=")return a<=b;if(op===">")return a>b;if(op===">=")return a>=b;
 return fail("比較に対応していません。");
}
function sameBlock(block,expected) {
 if(block?.typeId!==expected.type?.id)return false;
 const a=block.permutation.getAllStates(), b=expected.getAllStates();
 return Object.keys(a).length===Object.keys(b).length && Object.keys(a).every(k=>own(b,k)&&a[k]===b[k]);
}
function writeBlock(ctx, point, type, permutation=false) {
 const block=ctx.player.dimension.getBlock(point);
 if(!block)fail("読み込まれていないブロックです。");
 const row=ctx.recording&&ctx.records.get(ctx.recording);
 const key=ctx.player.dimension.id+":"+point.x+","+point.y+","+point.z;
 if(row&&!row.has(key)&&row.size>=EDIT_LIMIT)fail("記録は4096ブロックまでです。");
 const prior=row?.get(key)??{dimension:ctx.player.dimension,point,original:block.permutation};
 if(permutation)block.setPermutation(type);else block.setType(type);
 if(row){prior.expected=block.permutation;row.set(key,prior);}
}

function buildPlan(a, base, resolve) {
 const origin=xyz(a.origin), r=int(a.rotation,0,270);
 if(r%90!==0)fail("回転は0・90・180・270度です。");
 if(typeof a.mirror!=="boolean"||typeof a.replace!=="boolean")fail("mirror / replaceはTrueかFalseです。");
 if(!(a.palette instanceof Map)||a.palette.size<1||a.palette.size>32)fail("材料辞書は1〜32種類です。");
 const materials=new Map();
 for(const [key,type] of a.palette){
  if(typeof key!=="string"||!/^[!-~]$/.test(key)||key===".")fail("材料の記号は . 以外の半角1文字です。");
  materials.set(key,resolve(id(type)));
 }
 if(!Array.isArray(a.layers)||a.layers.length<1||a.layers.length>24)fail("設計図の高さは1〜24層です。");
 const depth=a.layers[0]?.length, width=a.layers[0]?.[0]?.length;
 if(!Number.isInteger(depth)||depth<1||depth>32||!Number.isInteger(width)||width<1||width>32)fail("各層は1×1〜32×32です。");
 const items=[];
 for(let y=0;y<a.layers.length;y++){
  const layer=a.layers[y];
  if(!Array.isArray(layer)||layer.length!==depth)fail("すべての層で奥行きを揃えてください。");
  for(let z=0;z<depth;z++){
   const line=layer[z];
   if(typeof line!=="string"||line.length!==width)fail("各行の長さを揃えてください。");
   for(let x=0;x<width;x++){
    const letter=line[x];
    if(letter===".")continue;
    if(!materials.has(letter))fail("材料辞書にない記号: "+letter);
    if(items.length===EDIT_LIMIT)fail("設計図は4096ブロックまでです。");
    const u=a.mirror?width-1-x:x;
    const [dx,dz]=r===0?[u,z]:r===90?[-z,u]:r===180?[-u,-z]:[z,-u];
    const point=xyz([base.x+origin.x+dx,base.y+origin.y+y,base.z+origin.z+dz]);
    items.push({point,permutation:materials.get(letter)});
   }
  }
 }
 return items;
}

const axes=["x","y","z"];
function contains(point,p,q){
 return axes.every(k=>{const n=Math.floor(point[k]);return n>=Math.min(p[k],q[k])&&n<=Math.max(p[k],q[k]);});
}

function shapePlan(shape,p,q,permutation) {
 const items=[];
 const add=point=>{
  if(items.length>=EDIT_LIMIT)fail("立体は4096ブロックまでです。");
  items.push({point,permutation});
 };
 if(shape==="line"){
  const first=axes.find(k=>p[k]!==q[k]);
  if(first&&p[first]>q[first])[p,q]=[q,p];
  const steps=Math.max(...axes.map(k=>Math.abs(q[k]-p[k])));
  if(steps>=EDIT_LIMIT)fail("直線は4096ブロックまでです。");
  for(let i=0;i<=steps;i++)add(Object.fromEntries(axes.map(k=>[k,p[k]+(steps?Math.round((q[k]-p[k])*i/steps):0)])));
  return items;
 }
 inside(shape,["box","frame","shell","cylinder","tube"]);
 const [x0,y0,z0]=axes.map(k=>Math.min(p[k],q[k]));
 const [x1,y1,z1]=axes.map(k=>Math.max(p[k],q[k]));
 const bound=(x1-x0+1)*(y1-y0+1)*(z1-z0+1);
 if(bound>32768)fail("立体の外接範囲は32768マスまでです。");
 const cx=(x0+x1)/2, cz=(z0+z1)/2, rx=(x1-x0+1)/2, rz=(z1-z0+1)/2;
 const ring=(x,z)=>((x-cx)/rx)**2+((z-cz)/rz)**2<=1;
 for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++)for(let z=z0;z<=z1;z++){
  if(shape==="cylinder"||shape==="tube"){
   if(!ring(x,z))continue;
   if(shape==="tube"&&ring(x-1,z)&&ring(x+1,z)&&ring(x,z-1)&&ring(x,z+1))continue;
  }else{
   const faces=Number(x===x0||x===x1)+Number(y===y0||y===y1)+Number(z===z0||z===z1);
   if((shape==="frame"&&faces<2)||(shape==="shell"&&faces<1))continue;
  }
  add({x,y,z});
 }
 return items;
}

export function createLab(world, blockPermutation, ItemStack) {
 return (program, player, now=()=>0, records=new Map(), trace=null) => {
  const global=new Map(), scores=new Map(), regions=new Map();
  const ctx={player,records,recording:null,scores,world,commands:0,nativeCalls:0,event:null};
  let budget=0;
  function spend(){if(--budget<0)fail("命令数が上限に達しました。ループを見直してください。");}

  function points(start,end,coordinates){
   const absolute=inside(coordinates,["relative","absolute"])==="absolute";
   const offset=pos=>{const p=xyz(pos);return xyz(axes.map(k=>p[k]+(absolute?0:Math.floor(player.location[k]))));};
   return [offset(start),offset(end)];
  }
  function* placePlan(plan,replace) {
     const dimension=player.dimension, row=ctx.recording&&records.get(ctx.recording);
     const keyOf=p=>dimension.id+":"+p.x+","+p.y+","+p.z;
     let count=0, added=0;
     for(const item of plan){
      const block=dimension.getBlock(item.point);
      if(!block)fail("設計図が未読み込みの範囲にかかっています。");
      item.original=block.permutation;
      if(!replace&&!isAir(block.typeId)&&!sameBlock(block,item.permutation))fail("既存ブロックと重なります。空いている場所を選んでください。");
      if(row&&!row.has(keyOf(item.point))&&++added+row.size>EDIT_LIMIT)fail("記録は4096ブロックまでです。");
      if(++count%24===0)yield 1;
     }
     let written=0, skipped=0, visited=0;
     for(const {point,permutation,original} of plan){
      const block=dimension.getBlock(point);
      if(!block||!sameBlock(block,original))skipped++;
      else if(!sameBlock(block,permutation)){
       const k=keyOf(point), prior=row?.get(k)??{dimension,point,original};
       block.setPermutation(permutation);
       if(row){prior.expected=block.permutation;row.set(k,prior);}
       written++;
      }
      if(++visited%24===0)yield 1;
     }
     if(skipped)player.sendMessage("[PyWorld] 途中で変化した "+skipped+" ブロックは置き換えませんでした。");
     return written;
  }
  const vector=p=>[p.x,p.y,p.z];
  const dict=o=>new Map(Object.entries(o));
  const asObject=(value,validate,max=24)=>{
   if(!(value instanceof Map)||value.size>max)fail("引数は辞書にしてください。");
   return Object.fromEntries([...value].map(([k,v])=>[string(k,64),validate(v)]));
  };
  const bool=v=>typeof v==="boolean"?v:fail("True または False が必要です。");
  const identifier=v=>/^[a-z0-9_]+:[a-z0-9_./-]+$/.test(string(v,96))?v:fail("名前空間つきのIDが必要です。");
  const withPoint=(value,coordinates="relative")=>{
   const relative=inside(coordinates,["absolute","relative"])==="relative";
   if(!Array.isArray(value)||value.length!==3)fail("座標・ベクトルはXYZの3項目です。");
   return Object.fromEntries(axes.map((k,i)=>[k,num(value[i])+(relative?player.location[k]:0)]));
  };
  const blockPoint=(value,coordinates)=>{const p=withPoint(value,coordinates);return xyz(vector(p).map(Math.floor));};
  const lookup=(id)=>{
   if(id===null||id===player.id)return player;
   const entity=world.getEntity(string(id,96));
   if(!entity||entity.dimension.id!==player.dimension.id)fail("同じ次元に対象エンティティが見つかりません。");
   if(entity.typeId==="minecraft:player")fail("Script APIの操作対象は自分と同じ次元の非プレイヤーです。");
   return entity;
  };
  const describe=e=>dict({id:e.id,type:e.typeId,position:vector(e.location),dimension:e.dimension.id});
  const propKey=key=>{
   if(!/^[a-zA-Z0-9_.:-]{1,48}$/.test(string(key,48)))fail("保存キーの形式が無効です。");
   return "pyworld."+key;
  };
  const property=(target,action,o)=>{
   if(action==="get"){const {key}=o(["key"]);return target.getDynamicProperty(propKey(key))??null;}
   const a=o(["key","value"]), key=propKey(a.key);
   if(a.value===null){target.setDynamicProperty(key,undefined);return null;}
   if(typeof a.value==="number")num(a.value);
   else if(typeof a.value==="string")string(a.value,512);
   else bool(a.value);
   const keys=target.getDynamicPropertyIds().filter(x=>x.startsWith("pyworld."));
   if(!keys.includes(key)&&keys.length>=128)fail("保存キーは128件までです。");
   target.setDynamicProperty(key,a.value);
   return null;
  };
  const describeItem=item=>item?dict({type:item.typeId,count:item.amount,name:item.nameTag??null}):null;
  const ownInventory=()=>{
   const c=player.getComponent("minecraft:inventory")?.container;
   if(!c)fail("プレイヤーの持ち物を取得できません。");
   return c;
  };
  const equipKeys=Object.freeze({mainhand:"Mainhand",offhand:"Offhand",head:"Head",chest:"Chest",legs:"Legs",feet:"Feet"});
  const ownEquipment=()=>{
   const e=player.getComponent("minecraft:equippable");
   if(!e)fail("プレイヤーの装備を取得できません。");
   return e;
  };
  const slotName=value=>equipKeys[inside(value,Object.keys(equipKeys))];
  const prepareItem=(a,current)=>{
   if(current&&!bool(a.replace))fail("すでにアイテムがあります。置き換える場合のみ replace=True を指定してください。");
   bool(a.replace);
   if(a.type===null){
    if(!a.replace)fail("スロットを空にするには replace=True が必要です。");
    return undefined;
   }
   const amount=int(a.count,1,64);
   const item=new ItemStack(identifier(a.type),amount);
   if(item.amount!==amount)fail("個数がこのアイテムの最大スタック数を超えています。");
   return item;
  };
  function itemsMatching(container,type){
   const result=[];
   for(let slot=0;slot<container.size;slot++){
    const item=container.getItem(slot);
    if(item?.typeId===type)result.push({slot,item});
   }
   return result;
  }
  function consumeItems(container,type,count){
   const matches=itemsMatching(container,type);
   const available=matches.reduce((sum,row)=>sum+row.item.amount,0);
   if(available<count)return dict({ok:false,removed:0,remaining:available});
   let needed=count;
   const plan=[];
   for(const {slot,item} of matches){
    if(needed===0)break;
    const amount=Math.min(needed,item.amount);
    needed-=amount;
    let after;
    if(amount<item.amount){
     after=item.clone();
     after.amount=item.amount-amount;
    }
    plan.push({slot,before:item,after});
   }
   const attempted=[];
   try{
    for(const row of plan){
     attempted.push(row);
     container.setItem(row.slot,row.after);
    }
   }catch(error){
    const failed=[];
    for(const row of attempted.reverse()){
     try{container.setItem(row.slot,row.before);}catch{failed.push(row.slot);}
    }
    if(failed.length)fail("消費に失敗し、戻せなかったスロットがあります: "+failed.join(", "));
    fail("消費を取り消しました: "+String(error.message??error));
   }
   return dict({ok:true,removed:count,remaining:available-count});
  }
  // Separate world-persistent objectives from the bridge and run-local scores.
  const boardId=value=>{
   if(typeof value!=="string"||value.length<5||value.length>16||
      !value.startsWith("pyw_")||/[^a-z0-9_]/.test(value))
    fail("スコアボードIDは pyw_ で始まる5〜16文字（小文字英数字と _）です。");
   return value;
  };
  const boardScore=value=>int(value,-2147483648,2147483647);
  const existingBoard=value=>{
   const objective=world.scoreboard.getObjective(boardId(value));
   if(!objective)fail("先に scoreboard.create でスコアボードを作成してください。");
   return objective;
  };
  const readBoardScore=objective=>objective?.hasParticipant(player)?objective.getScore(player)??null:null;
  const operations={
   "scoreboard.create":o=>{
    const a=o(["objective","display_name"],{display_name:null}), id=boardId(a.objective);
    const display=a.display_name===null?id:string(a.display_name,64);
    if(!display.trim()||/[\x00-\x1f\x7f\u2028\u2029]/u.test(display))fail("表示名は空でない1行にしてください。");
    if(world.scoreboard.getObjective(id))return false;
    world.scoreboard.addObjective(id,display);
    return true;
   },
   "scoreboard.get":o=>readBoardScore(world.scoreboard.getObjective(boardId(o(["objective"]).objective))),
   "scoreboard.set":o=>{
    const a=o(["objective","value"]), value=boardScore(a.value);
    existingBoard(a.objective).setScore(player,value);
    return value;
   },
   "scoreboard.add":o=>{
    const a=o(["objective","value"]), delta=boardScore(a.value), objective=existingBoard(a.objective);
    const value=boardScore((readBoardScore(objective)??0)+delta);
    objective.setScore(player,value);
    return value;
   },
   "world.players":o=>{o([]);return world.getAllPlayers().slice(0,128).map(p=>dict({id:p.id,name:p.name,position:vector(p.location),dimension:p.dimension.id}));},
   "world.absolute_time":o=>{o([]);return world.getAbsoluteTime();},
   "world.set_absolute_time":o=>world.setAbsoluteTime(int(o(["ticks"]).ticks,0,2**31-1)),
   "world.day":o=>{o([]);return world.getDay();},
   "world.time_of_day":o=>{o([]);return world.getTimeOfDay();},
   "world.set_time_of_day":o=>world.setTimeOfDay(int(o(["ticks"]).ticks,0,23999)),
   "entity.movement":o=>{
    const e=lookup(o(["id"],{id:null}).id);
    const flag=k=>typeof e[k]==="boolean"?e[k]:null;
    return dict({grounded:flag("isOnGround"),in_water:flag("isInWater"),falling:flag("isFalling"),sprinting:flag("isSprinting"),sneaking:flag("isSneaking")});
   },
   "entity.name_tag":o=>{
    const e=lookup(o(["id"],{id:null}).id);
    return typeof e.nameTag==="string"?e.nameTag:null;
   },
   "entity.set_name_tag":o=>{
    const a=o(["id","text"]),e=lookup(a.id);
    if(e===player)fail("表示名を変更できるのは同じ次元の非プレイヤーです。");
    e.nameTag=string(a.text,64);
   },
   "world.get_data":o=>property(world,"get",o),
   "world.set_data":o=>property(world,"set",o),
   "player.get_data":o=>property(player,"get",o),
   "player.set_data":o=>property(player,"set",o),
   "entity.query":o=>{
    const a=o(["radius","limit","type","tag"],{radius:16,limit:32,type:null,tag:null});
    const p={location:player.location,maxDistance:int(a.radius,1,128),closest:int(a.limit,1,128)};
    if(a.type!==null)p.type=identifier(a.type);
    if(a.tag!==null)p.tags=[string(a.tag,64)];
    return player.dimension.getEntities(p).slice(0,p.closest).map(describe);
   },
   "entity.spawn":o=>{
    const a=o(["type","position","coordinates"],{position:[0,0,2],coordinates:"relative"});
    return describe(player.dimension.spawnEntity(identifier(a.type),withPoint(a.position,a.coordinates)));
   },
   "entity.read":o=>describe(lookup(o(["id"],{id:null}).id)),
   "entity.velocity":o=>vector(lookup(o(["id"],{id:null}).id).getVelocity()),
   "entity.rotation":o=>{const p=lookup(o(["id"],{id:null}).id).getRotation();return [p.x,p.y];},
   "entity.view":o=>vector(lookup(o(["id"],{id:null}).id).getViewDirection()),
   "entity.effects":o=>lookup(o(["id"],{id:null}).id).getEffects().slice(0,128).map(e=>dict({type:e.typeId,amplifier:e.amplifier,duration:e.duration})),
   "entity.tags":o=>lookup(o(["id"],{id:null}).id).getTags().slice(0,256),
   "entity.add_tag":o=>{const a=o(["tag","id"],{id:null});return lookup(a.id).addTag(string(a.tag,64));},
   "entity.remove_tag":o=>{const a=o(["tag","id"],{id:null});return lookup(a.id).removeTag(string(a.tag,64));},
   "entity.impulse":o=>{
    const a=o(["vector","id"],{id:null}), v=withPoint(a.vector,"absolute");
    if(axes.some(k=>Math.abs(v[k])>16))fail("力は各軸 -16〜16 です。");
    return lookup(a.id).applyImpulse(v);
   },
   "entity.clear_velocity":o=>lookup(o(["id"],{id:null}).id).clearVelocity(),
   "entity.damage":o=>{const a=o(["amount","id"],{id:null});return lookup(a.id).applyDamage(int(a.amount,1,200));},
   "entity.remove":o=>{const e=lookup(o(["id"]).id);if(e===player)fail("プレイヤーは削除できません。");return e.remove();},
   "entity.trigger_event":o=>{const a=o(["id","event"]),entity=lookup(a.id);if(entity===player)fail("プレイヤーにはイベントを送れません。");return entity.triggerEvent(identifier(a.event));},
   "entity.teleport":o=>{
    const a=o(["id","position","coordinates","dimension"],{id:null,coordinates:"relative",dimension:null});
    if(a.dimension!==null&&a.coordinates!=="absolute")fail("次元を指定する移動は絶対座標で指定してください。");
    const options=a.dimension===null?{}:{dimension:world.getDimension(string(a.dimension,64))};
    return lookup(a.id).tryTeleport(withPoint(a.position,a.coordinates),options);
   },
   "player.block_hit":o=>{
    const a=o(["distance"],{distance:12}), h=player.getBlockFromViewDirection({maxDistance:int(a.distance,1,64)});
    return h?dict({type:h.block.typeId,position:vector(h.block.location),face:h.face}):null;
   },
   "player.entity_hits":o=>{
    const a=o(["distance"],{distance:12});
    return player.getEntitiesFromViewDirection({maxDistance:int(a.distance,1,64)}).slice(0,32)
     .map(h=>dict({entity:describe(h.entity),distance:h.distance}));
   },
   "player.inventory":o=>{
    o([]);const c=player.getComponent("minecraft:inventory").container;
    return Array.from({length:c.size},(_,i)=>describeItem(c.getItem(i)));
   },
   "player.inventory_slot":o=>{
    const a=o(["slot"]), c=player.getComponent("minecraft:inventory").container;
    return describeItem(c.getItem(int(a.slot,0,c.size-1)));
   },
   "player.equipment":o=>{
    o([]);const e=ownEquipment();
    return dict(Object.fromEntries(Object.entries(equipKeys).map(([key,slot])=>[key,describeItem(e.getEquipment(slot))])));
   },
   "player.equipment_slot":o=>describeItem(ownEquipment().getEquipment(slotName(o(["slot"]).slot))),
   "player.set_equipment_slot":o=>{
    const a=o(["slot","type","count","replace"],{count:1,replace:false}),e=ownEquipment(), slot=slotName(a.slot);
    return e.setEquipment(slot,prepareItem(a,e.getEquipment(slot)));
   },
   "player.set_inventory_slot":o=>{
    const a=o(["slot","type","count","replace"],{count:1,replace:false}),c=ownInventory(), slot=int(a.slot,0,c.size-1);
    const item=prepareItem(a,c.getItem(slot));c.setItem(slot,item);return describeItem(item);
   },
   "player.has_item":o=>{
    const a=o(["type","count"],{count:1}), type=identifier(a.type), count=int(a.count,1,2304);
    return itemsMatching(ownInventory(),type).reduce((sum,row)=>sum+row.item.amount,0)>=count;
   },
   "player.consume_item":o=>{
    const a=o(["type","count"],{count:1});
    return consumeItems(ownInventory(),identifier(a.type),int(a.count,1,2304));
   },
   "player.selected_slot":o=>{o([]);return player.selectedSlotIndex;},
   "player.set_selected_slot":o=>{player.selectedSlotIndex=int(o(["slot"]).slot,0,8);},
   "world.particle":o=>{
    const a=o(["type","position","coordinates"],{position:[0,1,0],coordinates:"relative"});
    player.dimension.spawnParticle(identifier(a.type),withPoint(a.position,a.coordinates));
   },
   "world.drop_item":o=>{
    const a=o(["type","count","position","coordinates"],{count:1,position:[0,0,1],coordinates:"relative"});
    return describe(player.dimension.spawnItem(new ItemStack(identifier(a.type),int(a.count,1,64)),withPoint(a.position,a.coordinates)));
   },
   "world.weather":o=>{o([]);return typeof player.dimension.getWeather==="function"?player.dimension.getWeather():null;},
   "block.read":o=>{
    const a=o(["position","coordinates"],{position:[0,-1,0],coordinates:"relative"});
    let block;
    try{block=player.dimension.getBlock(blockPoint(a.position,a.coordinates));}catch(error){
     if(["LocationInUnloadedChunkError","LocationOutOfWorldBoundariesError"].includes(error.name))return null;
     throw error;
    }
    return block?dict({type:block.typeId,position:vector(block.location??blockPoint(a.position,a.coordinates)),states:dict(block.permutation.getAllStates())}):null;
   },
   "block.set":o=>{
    const a=o(["type","position","coordinates","states"],{coordinates:"relative",states:new Map()});
    const point=blockPoint(a.position,a.coordinates);
    const states=asObject(a.states,v=>{
     if(typeof v==="number")return int(v,-128,128);
     if(typeof v==="string")return string(v,64);
     return bool(v);
    });
    writeBlock(ctx,point,blockPermutation.resolve(identifier(a.type),states),true);
   },
  };
  function* api(name,v,k) {
   const bind=(keys,def)=>args(keys,v,k,def);
   const player=ctx.player;
   const command=text=>{
    if(ctx.commands++>=40)fail("一度のイベントでコマンド40回までです。");
    const result=player.runCommand(text);
    if(result?.successCount===0)fail("マイクラがコマンドを拒否しました。");
    return result?.successCount??0;
   };
   const plain=()=>bind([]);
   const show=(fn)=>fn(string(bind(["text"]).text));
   if(name==="sum"){const a=bind(["items","start"],{start:0});return collection(a.items).reduce((total,v)=>num(total+num(v)),num(a.start));}
   if(name==="enumerate"){const a=bind(["items","start"],{start:0});return collection(a.items).map((v,i)=>[int(a.start,-1e9,1e9)+i,v]);}
   if(name==="sorted"){const a=bind(["items","reverse"],{reverse:false});if(typeof a.reverse!=="boolean")fail("reverseはTrue/Falseです。");return collection(a.items).sort((x,y)=>eq(x,y)?0:cmp("<",x,y)===(a.reverse===false)?-1:1);}
   if(name==="range"){if(k.length)fail("rangeのキーワードは未対応です。");return span(v);}
   if(name==="str")return pystr(bind(["value"]).value);
   if(name==="bool")return truth(bind(["value"]).value);
   if(name==="len"){const {value}=bind(["value"]);return (value instanceof Map?value.size: (typeof value==="string"||Array.isArray(value))?value.length:fail("lenに対応しない値です。"));}
   if(name==="int"||name==="float"){const {value}=bind(["value"]);const n=num(typeof value==="string"&&value.trim()?Number(value):value);return name==="int"?Math.trunc(n):n;}
   if(name==="abs"||name==="round"){const {value}=bind(["value"]);const n=num(value);if(name==="abs")return Math.abs(n);const i=Math.floor(n);return n-i===0.5?(i%2===0?i:i+1):Math.round(n);}
   if(name==="min"||name==="max"){if(k.length)fail("min/maxのキーワードは未対応です。");const list=(v.length===1&&Array.isArray(v[0])?v[0]:v).map(num);if(!list.length)fail("空のmin/maxです。");return (name==="min"?Math.min:Math.max)(...list);}
   switch(name){
    case "chat":return show(x=>player.sendMessage(x));
    case "title":return show(x=>player.onScreenDisplay.setTitle(x));
    case "set_actionbar":return show(x=>player.onScreenDisplay.setActionBar(x));
    case "set_subtitle":return show(x=>player.onScreenDisplay.updateSubtitle(x));
    case "wait":{const seconds=num(bind(["seconds"]).seconds);if(seconds<0||seconds>3600)fail("待機は0〜3600秒です。");if(seconds>0)yield {waitTicks:Math.ceil(seconds*20)};return null;}
    case "event_data":plain();return new Map(Object.entries(ctx.event??{}).map(([k,v])=>[k,Array.isArray(v)?[...v]:v]));
    case "game_tick":plain();return now();
    case "random_int":{
     const a=bind(["start","end"]), x=int(a.start,-1e6,1e6), y=int(a.end,-1e6,1e6);
     if(x>y)fail("乱数の最小値は最大値以下です。");
     return x+Math.floor(Math.random()*(y-x+1));
    }
    case "in_region":{
     const a=bind(["start","end"]), p=xyz(a.start), q=xyz(a.end);
     return contains(player.location,p,q);
    }
    case "watch_region":{
     const a=bind(["name","start","end","coordinates"],{coordinates:"absolute"});
     const key=string(a.name,48).trim();
     if(!key)fail("エリア名が必要です。");
     if(!regions.has(key)&&regions.size>=32)fail("エリアは32か所までです。");
     const [p,q]=points(a.start,a.end,a.coordinates);
     regions.set(key,{p,q,dimension:player.dimension.id,inside:contains(player.location,p,q)});
     return null;
    }
    case "unwatch_region":return regions.delete(string(bind(["name"]).name,48).trim());
    case "list_regions":plain();return [...regions.keys()];
    case "get_position":plain();return [player.location.x,player.location.y,player.location.z];
    case "get_dimension":plain();return player.dimension.id;
    case "has_tag":return player.hasTag(string(bind(["tag"]).tag,64));
    case "block_at":{
     const a=bind(["x","y","z","coordinates"],{x:0,y:-1,z:0,coordinates:"relative"});
     const absolute=inside(a.coordinates,["relative","absolute"])==="absolute";
     const p=xyz(["x","y","z"].map(axis=>Math.floor(num(a[axis])+(absolute?0:player.location[axis]))));
     try{return player.dimension.getBlock(p)?.typeId??null;}catch{return null;}
    }
    case "count_mobs":{
     const a=bind(["mob_id","radius"],{mob_id:"all",radius:8});const radius=int(a.radius,1,64);
     const params={location:player.location,maxDistance:radius,families:["mob"],closest:256};
     if(a.mob_id!=="all")params.type=id(a.mob_id);
     return player.dimension.getEntities(params).filter(entity=>entity.typeId!=="minecraft:player").length;
    }
    case "heal":{
     const a=bind(["amount"],{amount:20});const h=player.getComponent("minecraft:health");
     const amount=num(a.amount);if(amount<0)fail("回復量は0以上です。");
     return h.setCurrentValue(Math.min(h.effectiveMax,h.currentValue+amount));
    }
    case "clear_effect":return player.removeEffect(string(bind(["effect"]).effect,64));
    case "get_time":plain();return world.getTimeOfDay();
    case "set_time":return world.setTimeOfDay(int(bind(["ticks"]).ticks,0,23999));
    case "set_weather":{const a=bind(["weather","seconds"],{seconds:60});const w=inside(a.weather,["clear","rain","thunder"]);return player.dimension.setWeather(w[0].toUpperCase()+w.slice(1),int(Math.round(num(a.seconds)*20),1,72000));}
    case "player_name":plain();return player.name;
    case "player_x":case "player_y":case "player_z":plain();return player.location[name.at(-1)];
    case "is_sneaking":plain();return player.isSneaking;
    case "player_health":plain();return player.getComponent("minecraft:health").currentValue;
    case "set_health":{const h=player.getComponent("minecraft:health");return h.setCurrentValue(Math.min(h.effectiveMax,Math.max(0,num(bind(["value"]).value))));}
    case "give_item":{const a=bind(["item_id","count"],{count:1});return command("give @s "+id(a.item_id)+" "+int(a.count,1,64));}
    case "item_count":{const wanted=id(bind(["item_id"]).item_id);const c=player.getComponent("minecraft:inventory").container;let n=0;for(let i=0;i<c.size;i++){const item=c.getItem(i);if(item?.typeId===wanted)n+=item.amount;}return n;}
    case "get_score":case "set_score":case "add_score":case "reset_score":{
     const keys=name==="set_score"||name==="add_score"?["name","value","scope"]:["name","scope"];
     const a=bind(keys,{name:"得点",scope:"player"});
     const key=scopeName(a.scope)+":"+string(a.name,64);
     const prior=scores.get(key)??0;
     if(name==="get_score")return prior;
     scores.set(key,name==="reset_score"?0:num((name==="add_score"?prior:0)+num(a.value)));return null;
    }
    case "add_tag":case "remove_tag":{const tag=string(bind(["tag"]).tag,64);return name==="add_tag"?player.addTag(tag):player.removeTag(tag);}
    case "apply_effect":{const a=bind(["effect","seconds","level"],{seconds:10,level:1});const duration=int(Math.round(num(a.seconds)*20),1,72000);return player.addEffect(string(a.effect,64),duration,{amplifier:int(a.level,1,10)-1});}
    case "play_sound":{const a=bind(["sound","volume","pitch"],{volume:1,pitch:1});if(num(a.volume)<0||a.volume>4||num(a.pitch)<0.1||a.pitch>4)fail("音量または音程が範囲外です。");return player.playSound(string(a.sound,96),{volume:a.volume,pitch:a.pitch});}
    case "set_game_mode":return command("gamemode "+inside(bind(["mode"]).mode,["survival","creative","adventure","spectator"])+" @s");
    case "set_difficulty":return command("difficulty "+inside(bind(["difficulty"]).difficulty,["peaceful","easy","normal","hard"]));
    case "set_game_rule":{
     const a=bind(["rule","enabled"]);
     const rules=["keepInventory","doDaylightCycle","doWeatherCycle","doMobSpawning","mobGriefing","doFireTick","naturalRegeneration","pvp","showCoordinates"];
     if(typeof a.enabled!=="boolean")fail("ゲームルールの値はTrue/Falseです。");return command("gamerule "+inside(a.rule,rules).toLowerCase()+" "+a.enabled);
    }
    case "add_experience":{const a=bind(["amount","unit"],{unit:"points"});const unit=inside(a.unit,["points","levels"]);return command("xp "+int(a.amount,unit==="points"?0:-10000,10000)+(unit==="levels"?"L":"")+" @s");}
    case "script_api_names":plain();return Object.keys(operations).sort();
    case "script_api":{
     const a=bind(["name","options"],{options:new Map()});
     const path=string(a.name,64);
     if(!own(operations,path))fail("対応していないScript API: "+path);
     if(ctx.nativeCalls++>=96)fail("一度のイベントでScript APIは96回までです。");
     try{return operations[path]((keys,defaults)=>args(keys,[],Object.entries(asObject(a.options,x=>x)),defaults));}
     catch(error){fail(path+": "+String(error.message??error));}
    }
    case "command_names":plain();return [...commandNames];
    case "run_command":case "try_command":{
     const text=parseWorldCommand(bind(["command"]).command);
     if(name==="run_command")return command(text);
     if(ctx.commands++>=40)fail("一度のイベントでコマンド40回までです。");
     try {
      const n=player.runCommand(text)?.successCount??0;
      return new Map([["ok",n>0],["count",n],["error",n>0?null:"成功数が0でした。"]]);
     }catch(error){return new Map([["ok",false],["count",0],["error",String(error.message??error).slice(0,500)]]);}
    }
    case "list_builds":plain();return [...records.keys()];
    case "remember_blocks":{const n=string(bind(["name"],{name:"作品"}).name,32);if(!records.has(n)&&records.size>=8)fail("記録は8件までです。");if(records.has(n))fail("同名の記録があります。先に元に戻してください。");records.set(n,new Map());ctx.recording=n;return null;}
    case "restore_blocks":{const n=string(bind(["name"],{name:"作品"}).name,32);const row=records.get(n);if(!row)fail("設置記録がありません。");if(ctx.recording===n)ctx.recording=null;
     let count=0;
     for(const [k,p] of [...row].reverse()){
      try {const block=p.dimension.getBlock(p.point);if(sameBlock(block,p.expected)){block.setPermutation(p.original);row.delete(k);}} catch {}
      if(++count%24===0)yield 1;
     }
     if(row.size)player.sendMessage("別の変更や未読み込みがある "+row.size+" ブロックは戻しませんでした。");else records.delete(n);return row.size;}
    case "build_blueprint":{
     const a=bind(["layers","palette","origin","rotation","mirror","replace","coordinates"],{origin:[0,0,3],rotation:0,mirror:false,replace:true,coordinates:"relative"});
     if(typeof a.replace!=="boolean")fail("replace は True か False です。");
     const absolute=inside(a.coordinates,["relative","absolute"])==="absolute";
     const base=Object.fromEntries(["x","y","z"].map(k=>[k,absolute?0:Math.floor(player.location[k])]));
     const plan=buildPlan(a,base,type=>blockPermutation.resolve(type));
     return yield* placePlan(plan,a.replace);
    }
    case "build_shape":{
     const a=bind(["shape","block_id","start","end","coordinates","replace"],{coordinates:"relative",replace:true});
     if(typeof a.replace!=="boolean")fail("replace は True か False です。");
     const [p,q]=points(a.start,a.end,a.coordinates);
     const material=blockPermutation.resolve(id(a.block_id));
     return yield* placePlan(shapePlan(a.shape,p,q,material),a.replace);
    }
    case "fill_blocks":{
     const a=bind(["block_id","start","end","coordinates"],{coordinates:"absolute"});
     const absolute=inside(a.coordinates,["relative","absolute"])==="absolute";
     const offset=pos=>{const p=xyz(pos);return xyz(["x","y","z"].map(k=>p[k]+(absolute?0:Math.floor(player.location[k]))));};
     const p=offset(a.start), q=offset(a.end), type=id(a.block_id);
     const volume=Object.keys(p).reduce((t,k)=>t*(Math.abs(q[k]-p[k])+1),1);
     if(ctx.recording){
      if(volume>EDIT_LIMIT)fail("記録中の一括設置は4096ブロックまでです。");
      let n=0;
      for(let x=Math.min(p.x,q.x);x<=Math.max(p.x,q.x);x++)for(let y=Math.min(p.y,q.y);y<=Math.max(p.y,q.y);y++)for(let z=Math.min(p.z,q.z);z<=Math.max(p.z,q.z);z++){writeBlock(ctx,{x,y,z},type);if(++n%24===0)yield 1;}
     }else{if(volume>32768)fail("一括設置は32768ブロックまでです。");command("fill "+[p.x,p.y,p.z,q.x,q.y,q.z,type].join(" "));}
     return null;
    }
    case "place_block":case "teleport":case "spawn_mob":{
     const place=name==="place_block", spawn=name==="spawn_mob", label=place?"block_id":"mob_id";
     const a=bind([...(place||spawn?[label]:[]),"x","y","z","coordinates"],{x:0,y:place?-1:0,z:place?1:spawn?2:0,coordinates:"relative"});
     const absolute=inside(a.coordinates,["absolute","relative"])==="absolute";
     const point={};
     for(const axis of ["x","y","z"])point[axis]=num(a[axis])+(absolute?0:place?Math.floor(player.location[axis]):player.location[axis]);
     if(place){for(const axis of ["x","y","z"])point[axis]=Math.floor(point[axis]);return writeBlock(ctx,point,id(a[label]));}
     if(spawn)return player.dimension.spawnEntity(id(a[label]),point);
     return player.teleport(point);
    }
    default:return fail("未知の命令: "+name);
   }
  }
  function* value(e,vars,d=0){
   spend();if(d>40||!Array.isArray(e))fail("式の入れ子が深すぎます。");
   const v=x=>value(x,vars,d+1);
   switch(e[0]){
    case "literal": if(!["number","string","boolean"].includes(typeof e[1])&&e[1]!==null)fail("不正な値です。");return e[1];
    case "name":if(vars.has(e[1]))return vars.get(e[1]);if(global.has(e[1]))return global.get(e[1]);return fail("未定義: "+e[1]);
    case "list":{const x=[];for(const a of e[1])x.push(yield* v(a));return x;}
    case "map":{const x=new Map();for(const [a,b] of e[1]){const key=yield* v(a);if(Array.isArray(key)||key instanceof Map)fail("辞書キーに使えません。");x.set(key,yield* v(b));}return x;}
    case "index":{const found=slot(yield* v(e[1]),yield* v(e[2]));if(!found.exists)fail("辞書にキーがありません。");return found.read();}
    case "method":{const target=yield* v(e[2]), values=[];for(const expr of e[3])values.push(yield* v(expr));return method(e[1],target,values);}
    case "bin":return bin(e[1],yield* v(e[2]),yield* v(e[3]));
    case "unary":{const x=yield* v(e[2]);return e[1]==="not"?!truth(x):e[1]==="-u"?-num(x):num(x);}
    case "logic":{let x=null;for(const a of e[2]){x=yield* v(a);if(truth(x)===(e[1]==="or"))break;}return x;}
    case "compare":{let x=yield* v(e[1]);for(const [op,y] of e[2]){const z=yield* v(y);if(!cmp(op,x,z))return false;x=z;}return true;}
    case "choice":return yield* v(truth(yield* v(e[1]))?e[2]:e[3]);
    case "join":{let s="";for(const x of e[1])s=string(s+pystr(yield* v(x)));return s;}
    case "call":{const values=[],kw=[];for(const x of e[2])values.push(yield* v(x));for(const[k,x]of e[3])kw.push([k,yield* v(x)]);
     if(own(program.functions,e[1]))return yield* call(e[1],values,kw,d+1);
     let result;
     try{result=yield* api(e[1],values,kw);}
     catch(error){throw Error(e[1]+": "+String(error.message??error),{cause:error});}
     return ["string","number","boolean"].includes(typeof result)||Array.isArray(result)||result instanceof Map?result:null;}
    default:return fail("未知の式です。");
   }
  }
  function* call(name,values,kw,d=0){
   spend();if(d>40)fail("関数が深く呼び出されています。");
   if(!own(program.functions,name))fail("関数が存在しません。");
   const f=program.functions[name], defaults=Object.create(null);
   for(let i=0;i<f.defaults.length;i++)defaults[f.params[f.params.length-f.defaults.length+i]]=yield* value(f.defaults[i],global,d+1);
   const vars=new Map(Object.entries(args(f.params,values,kw,defaults)));
   const r=yield* block(f.body,vars,d+1);return r?.[0]===RETURN?r[1]:null;
  }
  function* block(body,vars,d=0){
   if(d>40)fail("処理の入れ子が深すぎます。");
   for(const i of body){
    try{
    const sourceLine=i.at(-1)?.line;
    if(trace&&Number.isInteger(sourceLine)&&sourceLine>=1&&sourceLine<=50000)trace(sourceLine);
    spend();const v=x=>value(x,vars,d+1),sub=x=>block(x,vars,d+1);
    if(i[0]==="expr")yield* v(i[1]);
    else if(i[0]==="set") vars.set(i[1],yield* v(i[2]));
    else if(i[0]==="unpack"){
     const row=collection(yield* v(i[2]));
     if(row.length!==i[1].length)fail("代入する変数の数と値の数が合いません。");
     i[1].forEach((name,index)=>vars.set(name,row[index]));
    }
    else if(i[0]==="set_item"){
     if(i[4]){
      const found=slot(yield* v(i[1]),yield* v(i[2]));
      if(!found.exists)fail("辞書にキーがありません。");
      const previous=found.read();
      found.write(bin(i[4],previous,yield* v(i[3])));
     }else{
      const input=yield* v(i[3]);
      slot(yield* v(i[1]),yield* v(i[2])).write(input);
     }
    }
    else if(i[0]==="return")return [RETURN,yield* v(i[1])];
    else if(i[0]==="break")return [BREAK];
    else if(i[0]==="continue")return [CONTINUE];
    else if(i[0]==="if"){const r=yield* sub(truth(yield* v(i[1]))?i[2]:i[3]);if(r)return r;}
    else if(i[0]==="for"||i[0]==="while"){
     const isFor=i[0]==="for";
     const seq=isFor?yield* v(i[2]):[0];
     const iter=seq instanceof Map?[...seq.keys()]:seq;
     if(!Array.isArray(iter)&&typeof iter!=="string")fail("forはrange・リスト・文字列・辞書に対応します。");
     let broken=false;
     for(let j=0;;j++){
      if(trace&&Number.isInteger(sourceLine)&&sourceLine>=1&&sourceLine<=50000)trace(sourceLine);
      if(!(isFor?j<iter.length:truth(yield* v(i[1]))))break;
      spend();
      if(isFor){
       if(Array.isArray(i[1])){
        const row=collection(iter[j]);
        if(row.length!==i[1].length)fail("forで受け取る変数の数が合いません。");
        i[1].forEach((name,index)=>vars.set(name,row[index]));
       }else vars.set(i[1],iter[j]);
      }
      const r=yield* sub(isFor?i[3]:i[2]);
      if(r?.[0]===BREAK){broken=true;break;}
      if(r?.[0]===RETURN)return r;
      yield 0;
     }
     if(!broken){const r=yield* sub(isFor?i[4]:i[3]);if(r)return r;}
    }else fail("未知の文です。");
    }catch(error){
     const line=i.at(-1)?.line;
     if(Number.isInteger(line)&&line>=1&&line<=50000&&!error.pyworldLine)error.pyworldLine=line;
     throw error;
    }
    yield 0;
   }
  }
  return {
   pollRegions(){
    if(!regions.size)return [];
    const position=player.location, dimension=player.dimension.id;
    const events=[];
    for(const [region,a] of regions){
     const next=dimension===a.dimension&&contains(position,a.p,a.q);
     if(next===a.inside)continue;
     a.inside=next;
     events.push({region,kind:next?"enter_region":"leave_region",dimension,region_dimension:a.dimension,position:axes.map(k=>position[k])});
    }
    return events;
   },
   *entry(){budget=16000;ctx.commands=0;ctx.nativeCalls=0;ctx.event={kind:"run",dimension:player.dimension.id};yield* block(program.entry,global);},
   *event(name,snapshot={}){budget=16000;ctx.commands=0;ctx.nativeCalls=0;ctx.event=snapshot;yield* call(name,[],[]);}
  };
 };
}
