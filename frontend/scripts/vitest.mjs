// Vitest loads itself twice, and fails, when the shell's path starts with "c:" instead of "C:" (common in
// VS Code terminals on Windows). Switch to the real path first, then start Vitest as usual.
import { realpathSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

process.chdir(realpathSync.native("."));
await import(pathToFileURL(resolve("node_modules/vitest/vitest.mjs")).href);
