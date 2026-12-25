import { spawn, spawnSync } from "node:child_process";
import { createInterface } from "node:readline";
import { setTimeout as sleep } from "node:timers/promises";
import assert from "node:assert/strict";

if (!process.argv.includes("--qa-world")) {
  console.error("Use only in your existing disposable QA world: node tests/native-cycle.mjs --qa-world");
  process.exit(2);
}

const bridge = spawn(process.execPath, ["bridge/local.mjs"], {stdio:["pipe","pipe","inherit"]});
const events=[];
const stream=createInterface({input:bridge.stdout});
stream.on("line",line=>events.push(JSON.parse(line)));
bridge.stdin.on("error", ()=>{});
function send(action, options={}) {
  bridge.stdin.write(JSON.stringify({action,...options})+"\n");
}
async function waitFor(match, from=0, ms=15000) {
  const end=Date.now()+ms;
  for(let i=from;Date.now()<end;){
    while(i<events.length) {
      const e=events[i++];
      if(match(e))return e;
      if(["error","runtime_error"].includes(e.event))throw Error(e.message ?? e.reason ?? e.event);
    }
    if(bridge.exitCode!==null)throw Error("Bridge exited");
    await sleep(35);
  }
  throw Error("Timed out: " + events.slice(from).map(e=>e.event).slice(-18).join(", "));
}
const event=name=>e=>e.event===name;
function compile(text) {
  const p=spawnSync("python",["-B","-X","utf8","-c","import sys,json,compiler; print(json.dumps(compiler.compile_script(sys.stdin.read()),ensure_ascii=True,separators=(',',':')))"],{input:text,encoding:"utf8"});
  assert.equal(p.status,0,p.stderr);
  return p.stdout.trim();
}

try {
  await waitFor(event("idle"));
  send("copy");
  const pairing=await waitFor(event("copy"));
  console.log("In the existing QA world, paste this one-time loopback command and approve it in Minecraft:");
  console.log(pairing.text);
  const ready=await waitFor(event("ready"),0,190000);
  console.log("Real pack:",ready.packVersion);
  assert.ok(["0.4.6","0.4.7","1.0.0"].includes(ready.packVersion));
  const modern=ready.packVersion!=="0.4.6";
  if(modern)send("trace_mode",{enabled:false});
  for(let round=1;round<=20;round++) {
    const from=events.length;
    const code=compile("from pyworld import chat, wait\nchat('PyWorld QA "+round+"')\nwait(6)\nchat('Unexpected: old QA run "+round+" continued')\n");
    send("stage",{payload:code});
    await waitFor(event("armed"),from);
    send("go");
    await waitFor(event("running"),from);
    await waitFor(modern?e=>e.event==="run_state"&&e.state==="waiting":e=>e.event==="trace"&&e.line===3&&!e.recent,from);
    const stop=events.length;
    send("stop");
    await waitFor(e=>e.event==="ready"&&e.stopped,stop);
    assert.ok(!events.slice(from).some(e=>e.event==="idle"||e.event==="handshake"||e.event==="waiting"));
    console.log("PASS", round, "/20: changed source, started, waited, stopped; connection retained");
  }
  console.log("READY: 20 real game cycles, same socket");
} finally {
  send("quit");
  const end=Date.now()+7000;
  while(bridge.exitCode===null&&Date.now()<end)await sleep(50);
  if(bridge.exitCode===null)bridge.kill();
  stream.close();
}
