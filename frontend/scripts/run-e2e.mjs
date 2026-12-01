import { spawn, spawnSync } from "node:child_process";
import path from "node:path";
import process from "node:process";

const frontendDir = path.resolve(import.meta.dirname, "..");
const backendDir = path.resolve(frontendDir, "..", "backend");
const pythonExe = path.join(backendDir, ".venv", "Scripts", "python.exe");

async function waitForUrl(url, timeoutMs = 90_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch {
      // Server not listening yet
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`Timed out waiting for ${url}`);
}

function attachLogs(child, prefix) {
  child.stdout?.on("data", (d) => process.stdout.write(`[${prefix}] ${d}`));
  child.stderr?.on("data", (d) => process.stderr.write(`[${prefix}] ${d}`));
}

function killTree(child) {
  if (!child) return;
  child.stdout?.destroy();
  child.stderr?.destroy();
  if (!child.pid) return;
  if (process.platform === "win32") {
    spawnSync("taskkill", ["/pid", String(child.pid), "/t", "/f"], {
      stdio: "ignore",
    });
  } else {
    child.kill("SIGTERM");
  }
}

async function main() {
  const backend = spawn(
    pythonExe,
    ["-m", "uvicorn", "app.main:app", "--host", "localhost", "--port", "8000"],
    { cwd: backendDir, stdio: ["ignore", "pipe", "pipe"] }
  );
  attachLogs(backend, "api");

  const frontend = spawn("cmd.exe", ["/c", "npm", "run", "dev"], {
    cwd: frontendDir,
    stdio: ["ignore", "pipe", "pipe"],
  });
  attachLogs(frontend, "web");

  let exitCode = 1;
  try {
    await waitForUrl("http://localhost:8000/api/v1/health", 90_000);
    await waitForUrl("http://localhost:3000", 90_000);
    await waitForUrl("http://localhost:3000/app", 90_000);
    await waitForUrl("http://localhost:3000/app/upload", 90_000);
    await waitForUrl("http://localhost:3000/app/explorer", 90_000);
    await waitForUrl("http://localhost:3000/app/relationships", 90_000);
    await waitForUrl("http://localhost:3000/app/analytics", 90_000);
    await waitForUrl("http://localhost:3000/app/assistant", 90_000);
    await waitForUrl("http://localhost:3000/app/forecasting", 90_000);
    await waitForUrl("http://localhost:3000/app/entities", 90_000);
    await waitForUrl("http://localhost:3000/app/reports", 90_000);
    await waitForUrl("http://localhost:3000/app/settings", 90_000);

    const pw = spawn(
      "node",
      ["./node_modules/@playwright/test/cli.js", "test", "--workers=1"],
      { cwd: frontendDir, stdio: ["ignore", "pipe", "pipe"] }
    );
    attachLogs(pw, "e2e");

    exitCode = await new Promise((resolve) => {
      pw.on("exit", (code) => resolve(code ?? 1));
    });
  } finally {
    killTree(frontend);
    killTree(backend);
  }

  process.exit(exitCode);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
