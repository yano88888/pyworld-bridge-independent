// Bedrock command names, not Java Edition. Argument semantics belong to Minecraft.
export const commandNames=Object.freeze((
 "aimassist camera camerashake clear clearspawnpoint clone controlscheme damage daylock dialogue difficulty effect enchant event execute fill fog function "+
 "gamemode gamerule gametest give help hud inputpermission kill list locate loot me mobevent music packstack particle place playanimation playsound "+
 "recipe replaceitem ride say schedule scoreboard scriptevent setblock setmaxplayers setworldspawn spawnpoint spreadplayers stopsound structure summon "+
 "tag teleport tell tellraw testfor testforblock testforblocks tickingarea time title titleraw toggledownfall tp w weather xp experience msg alwaysday"
).split(" ").sort());
const allowed=new Set(commandNames);
// Pairing, server administration and debug/lifecycle operations are not game commands here.
const excluded=new Set("allowlist changesetting connect deop kick op permission project reload reloadconfig reloadpacketlimitconfig save script sendshowstoreoffer stop transfer wsserver wss".split(" "));
const fail=m=>{throw Error(m);};

function tokens(text){
 const out=[], stack=[];
 let start=0, quoted=false, escaped=false;
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(quoted){
   if(escaped)escaped=false;
   else if(c==="\\")escaped=true;
   else if(c==='"')quoted=false;
  }else if(c==='"')quoted=true;
  else if(c==="["||c==="{")stack.push(c==="["?"]":"}");
  else if(c==="]"||c==="}"){if(stack.pop()!==c)fail("コマンドの括弧を確認してください。");}
  else if(c===" "&&!stack.length){
   if(i>start)out.push(text.slice(start,i));
   start=i+1;
  }
 }
 if(quoted||stack.length)fail("コマンドの引用符・括弧を確認してください。");
 if(start<text.length)out.push(text.slice(start));
 return out;
}

function check(parts,i=0,depth=0){
 if(depth>8)fail("execute の入れ子は8段までです。");
 const name=parts[i]?.replace(/^\//,"");
 if(excluded.has(name))fail("サーバー管理・接続・デバッグ用のコマンドは実行できません。");
 if(!allowed.has(name))fail("対応するゲームコマンドを指定してください。");
 if(name==="scoreboard"){
  const words=parts.slice(i+1);
  if(words.some(x=>x.replace(/^"|"$/g,"").toLowerCase()==="pworld_ind")||
     words[0]==="players"&&words[1]==="reset"&&words.length<4)
   fail("接続用スコアボードを保護しています。reset には対象の objective を指定してください。");
 }
 if(name==="scriptevent"&&(!parts[i+1]||/^"?pworldind:/i.test(parts[i+1])))
  fail("接続用のスクリプトイベントは実行できません。");
 if(name!=="execute")return;
 let conditional=false;
 for(let j=i+1;j<parts.length;){
  const sub=parts[j++];
  if(sub==="run"){check(parts,j,depth+1);return;}
  let n=0;
  if(["align","anchored","as","at","in"].includes(sub))n=1;
  else if(sub==="positioned")n=parts[j]==="as"?2:3;
  else if(sub==="rotated")n=2;
  else if(sub==="facing")n=3;
  else if(sub==="if"||sub==="unless"){
   conditional=true;
   const test=parts[j++];
   if(test==="entity")n=1;
   else if(test==="blocks")n=10;
   else if(test==="block")n=parts[j+4]?.startsWith("[")?5:4;
   else if(test==="score")n=parts[j+2]==="matches"?4:5;
   else fail("execute の条件形式は未対応です。");
  }else fail("execute の構文を確認してください。");
  if(j+n>parts.length)fail("execute の引数が不足しています。");
  j+=n;
 }
 if(!conditional)fail("execute に run または条件を指定してください。");
}

export function parseWorldCommand(text){
 if(typeof text!=="string"||text.length>1000||/[\x00-\x1f\x7f\u2028\u2029]/u.test(text))fail("コマンドは1000文字以内の1行です。");
 const command=text.trim().replace(/^\//,"");
 // Free-text chat commands don't use the selector/JSON parser for message text.
 const head=command.match(/^[a-z][a-z0-9_]*(?= |$)/)?.[0];
 const parts=["say","me"].includes(head)?[head]:tokens(command);
 check(parts);
 return command;
}
