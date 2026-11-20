import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { setTimeout as delay } from "node:timers/promises";
import { Sandbox } from "@vercel/sandbox";
import { signSession } from "../lib/groq-session.mjs";

const baseSnapshot = "snap_d6aU9CxeIltMkrmHevXT3l2z9jyn";
const root = "/vercel/sandbox";

const digest = (value) => createHash("sha256").update(value).digest("hex");

async function ready(endpoint) {
  try {
    const response = await fetch(endpoint + "/api/capabilities", {
      cache: "no-store", signal: AbortSignal.timeout(2500)
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export default async function handler(req, res) {
  res.setHeader("Cache-Control", "private, no-store");
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).end();
  }
  const origin = "https://" + req.headers.host;
  if (req.headers.origin !== origin || !req.headers["content-type"]?.startsWith("application/json")) {
    return res.status(403).json({ error: "Open the studio to start processing." });
  }
  const key = req.body?.workspace;
  if (typeof key !== "string" || !/^[a-f0-9]{64}$/.test(key)) {
    return res.status(400).json({ error: "Invalid workspace." });
  }
  const name = "viralo-" + digest("workspace:" + origin + ":" + key).slice(0, 32);
  const secret = digest("access:" + origin + ":" + key);
  let stage = "opening workspace";
  try {
    const sandbox = await Sandbox.getOrCreate({
      name, source: { type: "snapshot", snapshotId: baseSnapshot },
      ports: [8766], resources: { vcpus: 2 }, timeout: 45 * 60_000,
      persistent: true, resume: true,
      snapshotExpiration: 0, keepLastSnapshots: { count: 1, deleteEvicted: true }
    });
    let port = 8766;
    const primary = new URL("/w/" + secret, sandbox.domain(port)).href;
    let endpoint = primary;
    let capabilities = await ready(primary);
    let legacyEndpoint, recoveryEndpoint, editorEndpoint, groqEndpoint;
    if (capabilities?.configured && !capabilities.reelEditor) {
      legacyEndpoint = primary;
      recoveryEndpoint = primary;
      if (sandbox.routes.some(route => route.port === 8767)) {
        const previous = new URL("/w/" + secret, sandbox.domain(8767)).href;
        if ((await ready(previous))?.sourceRecovery) recoveryEndpoint = previous;
      }
      port = 8768;
      if (!sandbox.routes.some(route => route.port === port)) {
        await sandbox.update({ ports: [...new Set([...sandbox.routes.map(r => r.port), port])] });
      }
      endpoint = new URL("/w/" + secret, sandbox.domain(port)).href;
      capabilities = await ready(endpoint);
    }
    const groqKey = process.env.GROQ_API_KEY;
    if (groqKey) {
      if (capabilities?.reelEditor && !capabilities.groqRelay) {
        editorEndpoint = endpoint;
        port = 8769;
        if (!sandbox.routes.some(route => route.port === port)) {
          await sandbox.update({ ports: [...new Set([...sandbox.routes.map(r => r.port), port])] });
        }
        endpoint = new URL("/w/" + secret, sandbox.domain(port)).href;
        capabilities = await ready(endpoint);
      }
      await sandbox.writeFiles([{
        path: root + "/.groq-session.json",
        content: Buffer.from(JSON.stringify({endpoint: origin + "/api/groq", token: signSession(name, groqKey)}))
      }]);
    }
    const retentionKey = process.env.VIRALO_RETENTION_SECRET;
    if (!retentionKey) throw new Error("Project cleanup is not configured");
    if (capabilities?.reelEditor && !capabilities.projectExpiry) {
      groqEndpoint = endpoint;
      port = 8770;
      if (!sandbox.routes.some(route => route.port === port)) {
        await sandbox.update({ ports: [...new Set([...sandbox.routes.map(r => r.port), port])] });
      }
      endpoint = new URL("/w/" + secret, sandbox.domain(port)).href;
      capabilities = await ready(endpoint);
    }
    await sandbox.writeFiles([{
      path: root + "/.retention-session.json",
      content: Buffer.from(JSON.stringify({endpoint: origin + "/api/schedule-expiry", token: signSession(name, retentionKey)}))
    }]);
    if (!capabilities?.projectExpiry) {
      stage = "starting engine";
      const sources = ["local_engine.py", "cloud_worker.py", "cloud_import.py", "reel_editor.py", "groq_client.py", "prepare_editor.py", "project_retention.py", "publisher_nasa.py",
        "fonts/NotoSans-Bold.ttf", "fonts/NotoSansDevanagari-Bold.ttf", "fonts/LICENSE"];
      const files = await Promise.all(sources.map(async file => ({
        path: root + "/" + file, content: await readFile(process.cwd() + "/" + file)
      })));
      await sandbox.writeFiles(files);
      const python = "/vercel/runtimes/python/bin/python";
      const pythonPath = root + "/editor-packages:" + root + "/packages";
      const installed = await sandbox.runCommand("test", ["-f", root + "/.editor-v1-ready"]);
      if (installed.exitCode !== 0) {
        await sandbox.writeFiles([{path: root + "/editor-runtime.tgz", content: await readFile(process.cwd() + "/engine-assets/editor-runtime.tgz")}]);
        const setup = await sandbox.runCommand({cmd:python, args:[root + "/prepare_editor.py"], env:{PYTHONPATH:pythonPath}});
        if (setup.exitCode !== 0) throw new Error("The editor installation did not complete.");
      }
      await sandbox.runCommand({
        cmd: "/vercel/runtimes/python/bin/python", args: [root + "/cloud_worker.py"],
        cwd: root, detached: true, env: {
          PYTHONPATH: pythonPath,
          PATH: root + "/packages/nodejs_wheel/bin:/vercel/runtimes/python/bin:/usr/local/bin:/usr/bin:/bin",
          VIRALO_WORKSPACE_SECRET: secret, VIRALO_SITE_ORIGIN: origin, VIRALO_PORT: String(port), VIRALO_RETENTION: "1",
          ...(process.env.YOUTUBE_COOKIES ? { YOUTUBE_COOKIES: process.env.YOUTUBE_COOKIES } : {}),
          ...(process.env.YOUTUBE_PROXY ? { YOUTUBE_PROXY: process.env.YOUTUBE_PROXY } : {})
        }
      });
      let online = false;
      for (let attempt = 0; attempt < 22 && !online; attempt++) {
        await delay(500);
        online = (await ready(endpoint))?.projectExpiry === true;
      }
      if (!online) throw new Error("Engine did not become ready");
    }
    return res.status(200).json({ endpoint, legacyEndpoint, recoveryEndpoint, editorEndpoint, groqEndpoint });
  } catch (error) {
    const status = error.status ?? error.statusCode ?? error.response?.status;
    console.error("Cloud studio", stage, status, String(error.message).replaceAll(key, "[private]").replaceAll(secret, "[private]").slice(0, 350));
    const limited = status === 429 || status === 402;
    return res.status(limited ? 429 : 503).json({ error: limited
      ? "Cloud processing has reached its free usage or concurrency limit. Please try again later."
      : "Your cloud studio could not start. Please try again shortly." });
  }
}
