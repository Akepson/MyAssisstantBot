import { chmodSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const scriptDirectory = path.dirname(fileURLToPath(import.meta.url));
const binariesDirectory = path.resolve(scriptDirectory, "../src-tauri/binaries");

const target = spawnSync("rustc", ["--print", "host-tuple"], {
  encoding: "utf8",
});
if (target.error || target.status !== 0) {
  throw target.error ?? new Error("Could not determine the Rust host target triple.");
}

const targetTriple = target.stdout.trim();
const isWindows = process.platform === "win32";
const filename = "myassistant-backend-" + targetTriple + (isWindows ? ".exe" : "");
const placeholder = path.join(binariesDirectory, filename);

mkdirSync(binariesDirectory, { recursive: true });

if (existsSync(placeholder)) {
  console.log("Tauri sidecar path is already staged: " + filename);
  process.exit(0);
}

const message = "This development placeholder is not used by Akepson's debug launcher.";
const contents = isWindows
  ? "@echo off\r\necho " + message + " 1>&2\r\nexit /b 1\r\n"
  : "#!/bin/sh\necho \"" + message + "\" >&2\nexit 1\n";

writeFileSync(placeholder, contents, { mode: 0o755 });
if (!isWindows) chmodSync(placeholder, 0o755);

console.log("Staged an inert Tauri development sidecar placeholder: " + filename);
