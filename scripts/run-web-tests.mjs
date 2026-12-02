import { spawnSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import path from "node:path";

const TEST_DIRS = ["lib", "app"];
const TEST_SUFFIXES = [".test.ts", ".test.mjs"];

function collectTests(dirPath, rootDir, out) {
  if (!existsSync(dirPath)) return;
  const entries = readdirSync(dirPath, { withFileTypes: true });
  for (const entry of entries) {
    const full = path.join(dirPath, entry.name);
    if (entry.isDirectory()) {
      collectTests(full, rootDir, out);
    } else if (entry.isFile() && TEST_SUFFIXES.some((s) => entry.name.endsWith(s))) {
      out.push(path.relative(rootDir, full));
    }
  }
}

const repoRoot = process.cwd();
const explicitArgs = process.argv.slice(2).filter(Boolean);

let testFiles;
if (explicitArgs.length > 0) {
  testFiles = explicitArgs;
} else {
  const discovered = [];
  for (const dir of TEST_DIRS) {
    collectTests(path.join(repoRoot, dir), repoRoot, discovered);
  }
  testFiles = discovered.sort();
}

if (testFiles.length === 0) {
  console.error("No test files found.");
  process.exit(1);
}

const tsxName = process.platform === "win32" ? "tsx.cmd" : "tsx";
const localTsx = path.join(repoRoot, "node_modules", ".bin", tsxName);
const runner = existsSync(localTsx) ? localTsx : tsxName;

const result = spawnSync(runner, ["--test", ...testFiles], {
  cwd: repoRoot,
  stdio: "inherit",
});

if (result.error) {
  console.error(`Failed to run ${runner}: ${result.error.message}`);
  process.exit(1);
}

process.exit(result.status ?? 1);
