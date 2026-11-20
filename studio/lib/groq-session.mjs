import { createHmac, timingSafeEqual } from "node:crypto";

const lifetime = 3600;
const workspacePattern = /^viralo-[a-f0-9]{32}$/;

function signature(payload, key) {
  return createHmac("sha256", key).update("viralo-groq-v1\n" + payload).digest("hex");
}

export function signSession(name, key, nowSeconds = Math.floor(Date.now() / 1000)) {
  if (!workspacePattern.test(name) || !key) throw new Error("Missing workspace or signing key");
  const payload = name + "." + (nowSeconds + lifetime);
  return payload + "." + signature(payload, key);
}

export function verifySession(token, key, nowSeconds = Math.floor(Date.now() / 1000)) {
  if (typeof token !== "string" || !key) return false;
  const parts = token.split(".");
  if (parts.length !== 3) return false;
  const [name, expires, mac] = parts;
  if (!workspacePattern.test(name) || !/^\d{10}$/.test(expires) || !/^[0-9a-f]{64}$/.test(mac)) return false;
  if (+expires <= nowSeconds || +expires > nowSeconds + lifetime) return false;
  return timingSafeEqual(Buffer.from(mac, "hex"), Buffer.from(signature(name + "." + expires, key), "hex"));
}
