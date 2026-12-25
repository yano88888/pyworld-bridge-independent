// Run local regression tests only. This does not launch Minecraft, pair, or prompt.
import { existsSync } from "node:fs";
import { spawnSync } from "node:child_process";

if (!existsSync("bridge/node_modules/ws/package.json")) {
  console.error("Missing the local ws dependency. Run Setup.cmd once while at the PC.");
  process.exit(2);
}
const python = ["-B", "-X", "utf8"];
const suites = [
  [process.execPath, ["--test", "tests/independent.test.mjs", "tests/encrypted-connection.test.mjs"]],
  ["python", [...python, "-m", "unittest", "discover", "-s", "tests", "-p", "*_test.py"]],
];
let failed = false;
for (const [command, args] of suites) {
  const result = spawnSync(command, args, {stdio:"inherit",windowsHide:true,timeout:180000});
  if (result.error) console.error(result.error.message);
  if (result.status !== 0) failed = true;
}
process.exitCode = failed ? 1 : 0;
