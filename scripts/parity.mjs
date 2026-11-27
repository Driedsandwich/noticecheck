import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { isDeepStrictEqual, parseArgs } from "node:util";
import { fileURLToPath } from "node:url";
import { check, sections } from "../web/check.mjs";

const { values } = parseArgs({ options: { set: { type: "string", default: "dev" }, score: { type: "boolean" } } });
if (!["dev", "test"].includes(values.set)) throw new Error("Use --set dev or --set test.");
const repoUrl = new URL("../", import.meta.url);
const root = fileURLToPath(repoUrl);
const sources = ["baseline.py", "common.py", "verify_quotes.py", "evaluate.py", "web/rules.mjs",
  "web/check.mjs", "web/time.mjs", "scripts/measure.py", "scripts/parity.mjs"];
const sha256 = Object.fromEntries(sources.map((file) =>
  [file, createHash("sha256").update(readFileSync(new URL(file, repoUrl))).digest("hex")]));
const args = ["-I", "scripts/measure.py", "--set", values.set];
if (values.score) args.push("--score");
const run = spawnSync(process.env.NOTICECHECK_PYTHON || "python3", args, {
  cwd: root, encoding: "utf8", maxBuffer: 8 * 1024 * 1024,
});
if (run.error) throw run.error;
if (run.status !== 0) throw new Error(run.stderr || "Python exited without a result.");
const { notices, expected, metrics, failures } = JSON.parse(run.stdout);
const mismatches = [];
const bySection = Object.fromEntries([...sections, "dropped"].map((key) => [key, 0]));
for (const { id, text } of notices) {
  const actual = check(text);
  const differences = Object.keys(bySection).filter((key) => {
    if (!isDeepStrictEqual(actual[key], expected[id][key])) return true;
    bySection[key]++;
    return false;
  });
  if (differences.length) mismatches.push({ id, differences });
}
console.log(JSON.stringify({
  set: values.set,
  parity: { matched: notices.length - mismatches.length, total: notices.length, bySection, mismatches },
  ...(values.score ? { metrics, failures, sha256 } : {}),
}, null, 2));
if (mismatches.length) process.exitCode = 1;
