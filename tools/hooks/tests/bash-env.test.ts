import { expect, test } from "bun:test";
import { spawn } from "node:child_process";
import { createServer, connect } from "node:net";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const ENV = resolve(import.meta.dir, "../bash-env.sh");

test("a command whose standard input is a socket reads an empty input", async () => {
  const path = join(mkdtempSync(join(tmpdir(), "bash-env-")), "s");
  const server = createServer(() => {}).listen(path);
  await new Promise((r) => server.once("listening", r));
  const sock = connect(path);
  await new Promise((r) => sock.once("connect", r));
  const child = spawn("bash", ["-c", "cat; echo ended"], { env: { ...process.env, BASH_ENV: ENV }, stdio: [sock, "pipe", "ignore"] });
  let out = "";
  child.stdout!.on("data", (d) => (out += d));
  const code = await Promise.race([new Promise((r) => child.once("exit", r)), Bun.sleep(3000).then(() => "hangs")]);
  child.kill();
  sock.destroy();
  server.close();
  expect([code, out.trim()]).toEqual([0, "ended"]);
});

test("a piped script keeps its input", () => {
  const r = Bun.spawnSync(["bash", "-c", "echo kept | bash -c cat"], { env: { ...process.env, BASH_ENV: ENV } });
  expect(r.stdout.toString().trim()).toBe("kept");
});

test("a hook script reads the input it gets through a socket", () => {
  const hook = join(mkdtempSync(join(tmpdir(), "bash-env-")), "hook.sh");
  writeFileSync(hook, "cat\n");
  // python hands the child a socket this process does not read itself
  const py = `import socket, subprocess, sys
a, b = socket.socketpair()
a.sendall(b"input")
a.shutdown(socket.SHUT_WR)
subprocess.run(["bash", sys.argv[1]], stdin=b, timeout=5)`;
  const r = Bun.spawnSync(["python3", "-c", py, hook], { env: { ...process.env, BASH_ENV: ENV } });
  expect(r.stdout.toString()).toBe("input");
});
