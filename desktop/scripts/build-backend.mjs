import { spawnSync } from "node:child_process";
import {
  chmodSync,
  copyFileSync,
  existsSync,
  mkdirSync,
  rmSync,
} from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDirectory = path.dirname(fileURLToPath(import.meta.url));
const repositoryRoot = path.resolve(scriptDirectory, "../..");
const desktopDirectory = path.join(repositoryRoot, "desktop");
const buildDirectory = path.join(desktopDirectory, ".build");
const pythonEnvironment = path.join(repositoryRoot, ".venv-desktop-build");
const pythonExecutable = path.join(pythonEnvironment, "bin", "python");
const targetDirectory = path.join(desktopDirectory, "src-tauri", "binaries");
const pyInstallerOutput = path.join(buildDirectory, "pyinstaller-dist");
const pyInstallerWork = path.join(buildDirectory, "pyinstaller-work");
const pyInstallerSpec = path.join(buildDirectory, "pyinstaller-spec");

function run(command, args, options = {}) {
  const result = spawnSync(command, args, {
    cwd: repositoryRoot,
    env: process.env,
    stdio: "inherit",
    ...options,
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(command + " exited with status " + (result.status ?? "unknown") + ".");
  }
}

function output(command, args) {
  const result = spawnSync(command, args, {
    cwd: repositoryRoot,
    encoding: "utf8",
    env: process.env,
  });
  if (result.error || result.status !== 0) {
    throw result.error ?? new Error(command + " exited with status " + result.status + ".");
  }
  return result.stdout.trim();
}

if (process.platform !== "darwin") {
  throw new Error(
    "The first packaged Akepson desktop target is macOS. Build the sidecar on a Mac with Tauri's native toolchain.",
  );
}

const targetTriple = output("rustc", ["--print", "host-tuple"]);
if (!targetTriple.endsWith("-apple-darwin")) {
  throw new Error("Unsupported macOS Rust target triple: " + targetTriple);
}

const buildPythonVersion = process.env.AKEPSON_PACKAGING_PYTHON ?? "3.15";
const uvEnvironment = {
  ...process.env,
  UV_PROJECT_ENVIRONMENT: pythonEnvironment,
};

console.log("Preparing the locked Akepson backend environment (Python " + buildPythonVersion + ")...");
run("uv", ["sync", "--locked", "--no-dev", "--python", buildPythonVersion], {
  env: uvEnvironment,
});

if (!existsSync(pythonExecutable)) {
  throw new Error("The isolated packaging Python was not created at " + pythonExecutable + ".");
}

console.log("Installing the pinned PyInstaller build tool...");
run("uv", ["pip", "install", "--python", pythonExecutable, "pyinstaller==6.22.3"]);

rmSync(buildDirectory, { recursive: true, force: true });
mkdirSync(pyInstallerOutput, { recursive: true });
mkdirSync(pyInstallerWork, { recursive: true });
mkdirSync(pyInstallerSpec, { recursive: true });

const entryPoint = path.join(desktopDirectory, "backend_entry.py");
const args = [
  "-m",
  "PyInstaller",
  "--clean",
  "--noconfirm",
  "--onefile",
  "--console",
  "--name",
  "myassistant-backend",
  "--paths",
  path.join(repositoryRoot, "src"),
  "--distpath",
  pyInstallerOutput,
  "--workpath",
  pyInstallerWork,
  "--specpath",
  pyInstallerSpec,
  "--collect-all",
  "myassistant",
  "--collect-all",
  "uvicorn",
  "--collect-all",
  "alembic",
  "--hidden-import",
  "uvicorn.loops.auto",
  "--hidden-import",
  "uvicorn.protocols.http.auto",
  "--hidden-import",
  "uvicorn.protocols.http.h11_impl",
  "--hidden-import",
  "uvicorn.protocols.http.httptools_impl",
  "--hidden-import",
  "uvicorn.protocols.websockets.auto",
  "--hidden-import",
  "uvicorn.protocols.websockets.websockets_impl",
  "--hidden-import",
  "uvicorn.lifespan.on",
  "--hidden-import",
  "uvicorn.lifespan.off",
  "--hidden-import",
  "uvloop",
  "--hidden-import",
  "httptools",
  "--hidden-import",
  "websockets",
  "--hidden-import",
  "sqlalchemy.dialects.sqlite",
  "--copy-metadata",
  "myassistantbot",
  entryPoint,
];

console.log("Building the standalone local API sidecar...");
run(pythonExecutable, args);

const binaryName = "myassistant-backend";
const builtBinary = path.join(pyInstallerOutput, binaryName);
if (!existsSync(builtBinary)) {
  throw new Error("PyInstaller did not produce the expected executable: " + builtBinary);
}

mkdirSync(targetDirectory, { recursive: true });
const stagedBinary = path.join(targetDirectory, binaryName + "-" + targetTriple);
copyFileSync(builtBinary, stagedBinary);
chmodSync(stagedBinary, 0o755);

console.log("Smoke-testing the bundled backend entry point...");
run(stagedBinary, ["--help"]);

console.log("Staged Tauri sidecar: " + path.relative(repositoryRoot, stagedBinary));
