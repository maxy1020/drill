// 刷題網站的跨裝置同步：POST /sync {token, code, state} → 與資料庫裡的紀錄合併後回傳。
// 用 text/plain 送 JSON，瀏覽器不需要 CORS preflight。
import "../../merge.js";
const { merge } = globalThis.DrillMerge;

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};
const json = (o, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { ...CORS, "Content-Type": "application/json" } });

async function sha256hex(s) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    const url = new URL(req.url);
    if (url.pathname !== "/sync" || req.method !== "POST") return json({ error: "not found" }, 404);
    const text = await req.text();
    if (text.length > 600000) return json({ error: "too large" }, 413);
    let body;
    try { body = JSON.parse(text); } catch { return json({ error: "bad json" }, 400); }
    if (!env.SYNC_TOKEN || !body || body.token !== env.SYNC_TOKEN) return json({ error: "bad token" }, 401);
    const code = typeof body.code === "string" ? body.code.trim().toUpperCase() : "";
    if (!/^[A-Z0-9-]{8,64}$/.test(code)) return json({ error: "bad code" }, 400);

    const k = await sha256hex("drill:" + code);
    const row = await env.DB.prepare("SELECT data FROM progress WHERE k = ?").bind(k).first();
    let stored = {};
    if (row) { try { stored = JSON.parse(row.data); } catch {} }
    const merged = merge(stored, body.state);
    const now = Date.now();
    await env.DB.prepare(
      "INSERT INTO progress (k, data, updated) VALUES (?, ?, ?) " +
      "ON CONFLICT(k) DO UPDATE SET data = excluded.data, updated = excluded.updated"
    ).bind(k, JSON.stringify(merged), now).run();
    return json({ state: merged, at: now });
  },
};
