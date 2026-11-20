import { send } from "@vercel/queue";
import { verifySession } from "../lib/groq-session.mjs";

const hour = 3600;
const topic = "viralo-project-expiry";

export async function schedule(req, res, publish = send) {
  res.setHeader("Cache-Control", "private, no-store");
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).end();
  }
  const key = process.env.VIRALO_RETENTION_SECRET;
  if (!key) return res.status(503).json({error:"Expiry scheduler is unavailable."});
  const token = /^Bearer (\S+)$/.exec(req.headers.authorization || "")?.[1];
  if (!verifySession(token, key)) return res.status(401).json({error:"Invalid worker session."});
  if (!req.headers["content-type"]?.startsWith("application/json")) {
    return res.status(415).json({error:"Expected a JSON project deadline."});
  }
  const {project, expiresAt} = req.body || {};
  const seconds = typeof expiresAt === "string" ? Math.ceil((Date.parse(expiresAt) - Date.now()) / 1000) : NaN;
  if (typeof project !== "string" || !/^[a-f0-9]{32}$/.test(project) || !Number.isFinite(seconds)
      || seconds > hour + 5 || seconds < -hour) {
    return res.status(400).json({error:"Invalid project or deadline."});
  }
  const workspace = token.split(".")[0];
  try {
    await publish(topic, {workspace, project}, {
      delaySeconds: Math.max(0, seconds),
      retentionSeconds: 7 * 86400,
      idempotencyKey: workspace + "-" + project,
    });
  } catch {
    return res.status(503).json({error:"Could not schedule project expiry."});
  }
  return res.status(202).json({scheduled:true});
}

export default function handler(req, res) {
  return schedule(req, res);
}
