import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import { after, before, test } from "node:test";
import handler from "../api/groq.mjs";
import { signSession, verifySession } from "../lib/groq-session.mjs";

const apiKey = "fake-groq-key-used-only-in-this-test";
const workspace = "viralo-" + "abcd".repeat(8);
const messages = [
  { role: "system", content: "Write a short hook and caption for this reel. Return JSON." },
  { role: "user", content: JSON.stringify({ source: "फाइनल", speech: "जीत आखिरी गेंद पर हुई", related_current_search_in_India: null }) }
];
const editRequest = JSON.stringify({ task: "edit", messages });
const plan = { title: "आखिरी गेंद", description: "फाइनल की आखिरी गेंद पर जीत।", tags: ["क्रिकेट", "फाइनल"], music: "pulse", style: "punch" };
const transcript = { text: "जीत", language: "hindi", words: [{ word: "जीत", start: 0.1, end: 0.6 }], segments: [] };

const clientFetch = globalThis.fetch;
const initialKey = process.env.GROQ_API_KEY;
let server;
let endpoint;
let token;

before(async () => {
  process.env.GROQ_API_KEY = apiKey;
  token = signSession(workspace, apiKey, Math.floor(Date.now() / 1000));
  server = createServer((req, res) => {
    res.status = code => { res.statusCode = code; return res; };
    res.json = value => {
      res.setHeader("Content-Type", "application/json");
      res.end(JSON.stringify(value));
    };
    handler(req, res).catch(() => res.status(500).end());
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  endpoint = "http://127.0.0.1:" + server.address().port + "/api/groq";
});

after(async () => {
  if (initialKey === undefined) delete process.env.GROQ_API_KEY;
  else process.env.GROQ_API_KEY = initialKey;
  if (server?.listening) await new Promise(resolve => server.close(resolve));
});

function post(body, contentType = "application/json", headers = {}, bearer = token) {
  return clientFetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": contentType, ...(bearer ? { Authorization: "Bearer " + bearer } : {}), ...headers },
    body
  });
}

function wav(seconds) {
  const samples = seconds * 16000;
  const dataSize = samples * 2;
  const bytes = Buffer.alloc(44 + dataSize);
  bytes.write("RIFF");
  bytes.writeUInt32LE(36 + dataSize, 4);
  bytes.write("WAVEfmt ", 8);
  bytes.writeUInt32LE(16, 16);
  bytes.writeUInt16LE(1, 20); // PCM
  bytes.writeUInt16LE(1, 22); // mono
  bytes.writeUInt32LE(16000, 24);
  bytes.writeUInt32LE(32000, 28);
  bytes.writeUInt16LE(2, 32);
  bytes.writeUInt16LE(16, 34);
  bytes.write("data", 36);
  bytes.writeUInt32LE(dataSize, 40);
  bytes.writeInt16LE(-1234, 44);
  return bytes;
}

test("a workspace session expires after an hour and rejects another key", () => {
  const now = 1700000000;
  const signed = signSession(workspace, apiKey, now);
  assert.ok(verifySession(signed, apiKey, now + 3599));
  assert.ok(!verifySession(signed, apiKey, now + 3600));
  assert.ok(!verifySession(signed.replace("abcd", "dcba"), apiKey, now));
  assert.ok(!verifySession(signed, "different-signing-key", now));
  assert.ok(!verifySession("invalid", apiKey, now));
});

test("an edit forwards the reel context and returns usable structured copy", async t => {
  let request;
  const completion = { choices: [{ message: { content: JSON.stringify(plan) } }] };
  const fetch = t.mock.method(globalThis, "fetch", async (url, init) => {
    request = new Request(url, init);
    return Response.json(completion);
  });
  const response = await post(editRequest);
  assert.equal(response.status, 200);
  const result = await response.json();
  assert.deepEqual(JSON.parse(result.choices[0].message.content), plan);
  assert.equal(fetch.mock.callCount(), 1);
  assert.equal(request.url, "https://api.groq.com/openai/v1/chat/completions");
  assert.equal(request.headers.get("authorization"), "Bearer " + apiKey);
  const payload = await request.json();
  assert.deepEqual(JSON.parse(payload.messages.find(m => m.role === "user").content), JSON.parse(messages[1].content));
  assert.equal(payload.response_format.type, "json_schema");
  assert.equal(payload.response_format.json_schema.strict, true);
  assert.deepEqual(payload.response_format.json_schema.schema.required.toSorted(), Object.keys(plan).toSorted());
  assert.equal(payload.model, "openai/gpt-oss-20b");
});

test("a worker's raw WAV becomes multipart with Hindi word timestamps", async t => {
  let request;
  t.mock.method(globalThis, "fetch", async (url, init) => {
    request = new Request(url, init);
    return Response.json(transcript);
  });
  const raw = wav(90);
  const response = await post(raw, "audio/wav", { "X-Viralo-Task": "transcribe", "X-Viralo-Language": "hi" });
  assert.equal(response.status, 200);
  const result = await response.json();
  assert.deepEqual(result.words, transcript.words);
  assert.equal(result.language, transcript.language);
  assert.equal(request.url, "https://api.groq.com/openai/v1/audio/transcriptions");
  assert.equal(request.headers.get("authorization"), "Bearer " + apiKey);
  const form = await request.formData();
  assert.equal(form.get("model"), "whisper-large-v3-turbo");
  assert.equal(form.get("response_format"), "verbose_json");
  assert.equal(form.get("language"), "hi");
  assert.deepEqual(form.getAll("timestamp_granularities[]").toSorted(), ["segment", "word"]);
  assert.deepEqual(Buffer.from(await form.get("file").arrayBuffer()), raw);
});

test("a timed reel edit asks for a grounded beat alongside post copy in a single call", async t => {
  let sent;
  const upstream = t.mock.method(globalThis, "fetch", async (_, init) => {
    sent = JSON.parse(init.body);
    return Response.json({ choices: [{ message: { content: JSON.stringify({ ...plan, emphasis_id: 1 }) } }] });
  });
  const context = { source: "Final", speech: "Wait. We won!", beats: [{id:0,quote:"Wait."},{id:1,quote:"We won!"}] };
  const request = () => JSON.stringify({ task:"edit", messages:[messages[0],{role:"user",content:JSON.stringify(context)}] });
  const response = await post(request());
  assert.equal(response.status, 200);
  assert.ok(sent.response_format.json_schema.schema.required.includes("emphasis_id"));
  assert.deepEqual(JSON.parse(sent.messages[1].content).beats, context.beats);
  context.beats[1].id = 37;
  assert.equal((await post(request())).status, 400);
  assert.equal(upstream.mock.callCount(), 1);
});

test("upstream quota errors hide private provider details", async t => {
  const privateError = "internal-upstream-detail";
  t.mock.method(globalThis, "fetch", async () => Response.json({
    error: { message: privateError + " " + apiKey }
  }, { status: 429 }));
  const response = await post(editRequest);
  assert.equal(response.status, 429);
  const body = await response.text();
  assert.ok(!body.includes(privateError));
  assert.ok(!body.includes(apiKey));
});

test("missing, invalid, and expired credentials stop before reaching the provider", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({}));
  const expired = signSession(workspace, apiKey, Math.floor(Date.now() / 1000) - 3601);
  for (const bearer of [null, "invalid-token", expired]) {
    const response = await post(editRequest, "application/json", {}, bearer);
    assert.equal(response.status, 401);
    await response.arrayBuffer();
  }
  assert.equal(fetch.mock.callCount(), 0);
});

test("oversized audio and edit payloads are rejected before forwarding", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({}));
  const audio = await post(wav(91), "audio/wav", { "X-Viralo-Task": "transcribe" });
  assert.equal(audio.status, 413);
  await audio.arrayBuffer();
  const oversizedEdit = JSON.stringify({ task: "edit", messages: [
    messages[0], { role: "user", content: "x".repeat(256_000) }
  ] });
  const edit = await post(oversizedEdit);
  assert.equal(edit.status, 413);
  await edit.arrayBuffer();
  assert.equal(fetch.mock.callCount(), 0);
});

test("missing Groq configuration disables the relay without contacting the provider", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({}));
  delete process.env.GROQ_API_KEY;
  try {
    const response = await post(editRequest);
    assert.equal(response.status, 503);
    const body = await response.text();
    assert.ok(!body.includes(token));
    assert.equal(fetch.mock.callCount(), 0);
  } finally {
    process.env.GROQ_API_KEY = apiKey;
  }
});
