import { verifySession } from "../lib/groq-session.mjs";

const audioLimit = 44 + 90 * 16000 * 2;
const groqBase = "https://api.groq.com/openai/v1";
const editSchema = {
  type: "object", additionalProperties: false,
  required: ["title", "description", "tags", "music", "style"],
  properties: {
    title: { type: "string" }, description: { type: "string" },
    tags: { type: "array", items: { type: "string" } },
    music: { type: "string", enum: ["pulse", "lofi", "cinematic"] },
    style: { type: "string", enum: ["punch", "clean", "cinema"] }
  }
};

async function readBody(req, limit) {
  const oversized = () => Object.assign(new Error("Payload too large."), { status: 413 });
  if (Number(req.headers["content-length"]) > limit) throw oversized();
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > limit) throw oversized();
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

function transcriptionForm(wav, language) {
  // The studio sends the standard 44-byte PCM WAV header from Python's wave module.
  if (wav.length <= 44 || (wav.length - 44) % 2 ||
      wav.toString("ascii", 0, 4) !== "RIFF" || wav.readUInt32LE(4) !== wav.length - 8 ||
      wav.toString("ascii", 8, 16) !== "WAVEfmt " || wav.readUInt32LE(16) !== 16 ||
      wav.readUInt16LE(20) !== 1 || wav.readUInt16LE(22) !== 1 || wav.readUInt32LE(24) !== 16000 ||
      wav.readUInt32LE(28) !== 32000 || wav.readUInt16LE(32) !== 2 || wav.readUInt16LE(34) !== 16 ||
      wav.toString("ascii", 36, 40) !== "data" || wav.readUInt32LE(40) !== wav.length - 44 ||
      (language && !/^[a-z]{2}$/.test(language))) return null;

  const form = new FormData();
  form.set("file", new Blob([wav], { type: "audio/wav" }), "speech.wav");
  form.set("model", "whisper-large-v3-turbo");
  form.set("response_format", "verbose_json");
  form.append("timestamp_granularities[]", "word");
  form.append("timestamp_granularities[]", "segment");
  if (language) form.set("language", language);
  return form;
}

function editRequest(bytes) {
  let request;
  try { request = JSON.parse(bytes.toString("utf8")); } catch { return null; }
  const messages = request?.messages;
  if (request?.task !== "edit" || !Array.isArray(messages) || messages.length !== 2 ||
      !messages.every((msg, i) => msg?.role === (i === 0 ? "system" : "user") &&
        typeof msg.content === "string" && msg.content.length > 0 && msg.content.length <= 6000)) return null;
  return JSON.stringify({
    model: "openai/gpt-oss-20b",
    messages: messages.map(({ role, content }) => ({ role, content })),
    reasoning_effort: "low", max_completion_tokens: 850,
    response_format: { type: "json_schema", json_schema: { name: "reel_edit", strict: true, schema: editSchema } }
  });
}

export default async function handler(req, res) {
  res.setHeader("Cache-Control", "private, no-store");
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).end();
  }
  const key = process.env.GROQ_API_KEY;
  if (!key) return res.status(503).json({ error: "Groq is not configured." });
  const token = /^Bearer (\S+)$/.exec(req.headers.authorization || "")?.[1];
  if (!verifySession(token, key)) return res.status(401).json({ error: "Invalid worker session." });
  const headers = { Authorization: "Bearer " + key };
  const type = req.headers["content-type"]?.split(";")[0];
  let path, body;
  try {
    if (type === "audio/wav" && req.headers["x-viralo-task"] === "transcribe") {
      path = "/audio/transcriptions";
      body = transcriptionForm(await readBody(req, audioLimit), req.headers["x-viralo-language"]);
    } else if (type === "application/json") {
      path = "/chat/completions";
      headers["Content-Type"] = "application/json";
      body = editRequest(await readBody(req, 24000));
    } else {
      return res.status(415).json({ error: "Unsupported task or content type." });
    }
    if (!body) return res.status(400).json({ error: "Invalid task payload." });
    const upstream = await fetch(groqBase + path, {
      method: "POST", headers, body, redirect: "error", signal: AbortSignal.timeout(8500)
    });
    if (!upstream.ok) {
      await upstream.body?.cancel();
      return res.status(upstream.status === 429 ? 429 : 502).json({ error: "Groq could not complete this task." });
    }
    const data = await upstream.json();
    return res.status(200).json(path === "/chat/completions"
      ? { choices: [{ message: { content: data.choices[0].message.content } }] }
      : { words: data.words, segments: data.segments, text: data.text, language: data.language });
  } catch (error) {
    if (error.status === 413) return res.status(413).json({ error: "Payload too large." });
    return res.status(502).json({ error: "The Groq task was interrupted." });
  }
}
